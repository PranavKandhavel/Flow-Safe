import socket
import json
import time
import threading
from packet import Packet

RECEIVER_PORT  = 5000
DASHBOARD_PORT = 5002
BUFFER_SIZE    = 8
ACK_DELAY      = 0.05
FEC_K          = 4

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("localhost", RECEIVER_PORT))
sock.settimeout(0.1)

dash_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

buffer           = []
received_packets = {}      # For duplicate detection
blocks           = {}      # b_id -> {"data": {}, "fec": None, "recovered": False}
expected_seq     = 0

stats = {
    "packets_arrived": 0,
    "total_received":  0,
    "corrupted":       0,
    "out_of_order":    0,
    "duplicates":      0,
    "buffer_used":     0,
    "buffer_size":     BUFFER_SIZE,
    "acks_sent":       0,
    "ack_ratio":       0.0,
}

pending_ack_seq  = None
pending_ack_addr = None
last_ack_time    = time.time()
ack_lock         = threading.Lock()

def xor_bytes(b1, b2):
    return bytes(x ^ y for x, y in zip(b1, b2))

def send_to_dashboard(event, packet=None, extra=None):
    msg = {"event": event, "time": time.time(), "stats": stats.copy()}
    if packet:
        msg["seq"]       = packet.seq_num
        msg["ack"]       = packet.ack
        msg["corrupted"] = packet.is_corrupted() if not packet.ack else False
    if extra:
        msg.update(extra)
    try:
        dash_sock.sendto(json.dumps(msg).encode(), ("localhost", DASHBOARD_PORT))
    except Exception:
        pass

def send_ack(seq, addr, reason="normal"):
    remaining_window = 32  # Keep flow-control un-choked so AIMD can work its magic!
    ack = Packet(seq_num=seq, data=b"", ack=True, window=remaining_window)
    sock.sendto(ack.to_bytes(), addr)
    stats["acks_sent"] += 1
    if stats["total_received"] > 0:
        stats["ack_ratio"] = round(stats["acks_sent"] / stats["total_received"], 2)
    print(f"  [ACK SENT] seq={seq} win={remaining_window} ({reason})")

def handle_data(seq, data, addr, is_recovered=False):
    global expected_seq, packets_since_last_ack, pending_ack_seq, pending_ack_addr, last_ack_time
    
    received_packets[seq] = data
    buffer.append(data)
    if len(buffer) > BUFFER_SIZE:
        buffer.pop(0)
    stats["buffer_used"] = len(buffer)
    
    # Fast forward expected_seq
    while expected_seq in received_packets:
        expected_seq += 1

    if is_recovered:
        print(f"  [FEC RECOVERY] Mathematically reconstructed packet {seq} 🛠️")
        send_to_dashboard("fec_recovered", extra={"seq": seq})
        send_ack(seq, addr, reason="fec_recovered")
    else:
        print(f"  [RECEIVED] Packet {seq} ✅")
        send_to_dashboard("received", extra={"seq": seq})
        
        packets_since_last_ack += 1
        with ack_lock:
            pending_ack_seq  = seq
            pending_ack_addr = addr

            if packets_since_last_ack >= 2:
                send_ack(pending_ack_seq, pending_ack_addr, reason="cumulative")
                send_to_dashboard("ack_sent", extra={"seq": pending_ack_seq})
                pending_ack_seq  = None
                pending_ack_addr = None
                packets_since_last_ack = 0
                last_ack_time = time.time()

def check_fec(b_id, addr):
    if b_id not in blocks: return
    blk = blocks[b_id]
    if blk["recovered"]: return
    if blk["fec"] is not None and len(blk["data"]) == FEC_K - 1:
        missing_seq = None
        for i in range(FEC_K):
            if (b_id * FEC_K + i) not in blk["data"]:
                missing_seq = b_id * FEC_K + i
                break
        
        fec_payload = blk["fec"]
        for seq, data in blk["data"].items():
            fec_payload = xor_bytes(fec_payload, data.ljust(len(blk["fec"]), b'\0'))
            
        blk["data"][missing_seq] = fec_payload
        blk["recovered"] = True
        handle_data(missing_seq, fec_payload, addr, is_recovered=True)

print("=" * 60)
print("  RECEIVER STARTED on port", RECEIVER_PORT)
print("=" * 60)

packets_since_last_ack = 0

while True:
    try:
        raw, addr = sock.recvfrom(4096)
        stats["packets_arrived"] += 1
    except socket.timeout:
        with ack_lock:
            if pending_ack_seq is not None and (time.time() - last_ack_time) >= ACK_DELAY:
                send_ack(pending_ack_seq, pending_ack_addr, reason="timer")
                send_to_dashboard("ack_sent", extra={"seq": pending_ack_seq})
                pending_ack_seq  = None
                pending_ack_addr = None
                packets_since_last_ack = 0
        continue
    except KeyboardInterrupt:
        break

    try:
        packet = Packet.from_bytes(raw)

        if packet.is_corrupted():
            stats["corrupted"] += 1
            print(f"  [CORRUPTED] Packet discarded ❌")
            send_to_dashboard("corrupted", packet)
            continue

        stats["total_received"] += 1

        if packet.fec:
            b_id = packet.fec_block_id
            if b_id not in blocks: blocks[b_id] = {"data": {}, "fec": None, "recovered": False}
            if blocks[b_id]["fec"] is None:
                blocks[b_id]["fec"] = packet.data
                print(f"  [RECEIVED FEC] Block {b_id} 🛡️")
                send_to_dashboard("received_fec", extra={"fec_block": b_id})
                check_fec(b_id, addr)
            continue

        if packet.seq_num in received_packets:
            stats["duplicates"] += 1
            print(f"  [DUPLICATE] Packet {packet.seq_num}")
            send_to_dashboard("duplicate", packet)
            send_ack(packet.seq_num, addr, reason="duplicate")
            continue

        b_id = packet.seq_num // FEC_K
        if b_id not in blocks: blocks[b_id] = {"data": {}, "fec": None, "recovered": False}
        blocks[b_id]["data"][packet.seq_num] = packet.data

        if packet.seq_num == expected_seq:
            handle_data(packet.seq_num, packet.data, addr)
            check_fec(b_id, addr)
        else:
            stats["out_of_order"] += 1
            print(f"  [OUT OF ORDER] Got {packet.seq_num}, expected {expected_seq}")
            send_to_dashboard("out_of_order", packet)
            
            # Even if out of order, we safely buffer it for FEC!
            handle_data(packet.seq_num, packet.data, addr)
            check_fec(b_id, addr)

    except KeyboardInterrupt:
        break
    except Exception as e:
        print(f"  [ERROR] {e}")
