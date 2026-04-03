import socket
import time
import random
import json
import threading
from packet import Packet

SERVER = ("localhost", 5000)
DASHBOARD_PORT = 5001
CONTROL_PORT   = 5003

# ================== SLOW & CLEAR MODE ==================
PACKET_DELAY     = 1.0     # Restored for presentation pacing
WINDOW_PAUSE     = 1.5     # Brief pause to let professor observe ACKs
LOSS_PROBABILITY = 0.25    # 25% loss - easy to observe
# ======================================================

ALPHA   = 0.125
BETA    = 0.25
srtt    = None
rttvar  = None
rto     = 2.0
MIN_RTO = 0.2
MAX_RTO = 10.0

def update_rtt(sample):
    global srtt, rttvar, rto
    if srtt is None:
        srtt   = sample
        rttvar = sample / 2
    else:
        rttvar = (1 - BETA) * rttvar + BETA * abs(srtt - sample)
        srtt   = (1 - ALPHA) * srtt  + ALPHA * sample
    rto = max(MIN_RTO, min(MAX_RTO, srtt + 4 * rttvar))

sock         = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
dash_sock    = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
control_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
control_sock.bind(("localhost", CONTROL_PORT))
control_sock.setblocking(False)

cwnd            = 1
ssthresh        = 8
receiver_window = 4

stats = {
    "sent": 0, "acked": 0, "retransmitted": 0, "lost": 0,
    "cwnd": cwnd, "ssthresh": ssthresh, "receiver_window": receiver_window,
    "throughput": 0, "rto": rto, "srtt": 0, "loss_pct": int(LOSS_PROBABILITY * 100),
}

import os

CHUNK_SIZE = 1000
FEC_K = 4

messages = []
fec_messages = {}
try:
    with open("sample.bmp", "rb") as f:
        file_data = f.read()
    for i in range(0, len(file_data), CHUNK_SIZE):
        messages.append(file_data[i:i+CHUNK_SIZE])
    while len(messages) % FEC_K != 0:
        messages.append(b"") # Padding
except FileNotFoundError:
    messages = [b"Dummy"] * 24

N = len(messages)

def xor_bytes(b1, b2):
    return bytes(x ^ y for x, y in zip(b1, b2))

total_blocks = N // FEC_K
for b_id in range(total_blocks):
    start = b_id * FEC_K
    max_len = max(len(messages[start+i]) for i in range(FEC_K))
    padded = [messages[start+i].ljust(max_len, b'\0') for i in range(FEC_K)]
    fec_payload = padded[0]
    for i in range(1, FEC_K):
        fec_payload = xor_bytes(fec_payload, padded[i])
    fec_messages[b_id] = fec_payload

def send_to_dashboard(event, seq=None, extra=None):
    msg = {"event": event, "time": time.time(), "stats": stats.copy(), "seq": seq, "total_packets": N}
    if extra: msg.update(extra)
    try:
        dash_sock.sendto(json.dumps(msg).encode(), ("localhost", DASHBOARD_PORT))
    except Exception: pass

send_to_dashboard("init_transfer", extra={"total_packets": N, "fec_k": FEC_K})

def poll_control():
    global LOSS_PROBABILITY
    try:
        data, _ = control_sock.recvfrom(256)
        cfg = json.loads(data.decode())
        if "loss" in cfg:
            LOSS_PROBABILITY = float(cfg["loss"])
            stats["loss_pct"] = int(LOSS_PROBABILITY * 100)
            print(f"  [CTRL] Loss → {LOSS_PROBABILITY*100:.0f}%")
    except: pass

def unreliable_send(data, addr):
    if random.random() < LOSS_PROBABILITY:
        print(f"    [DROPPED] Packet lost by network 💀")
        stats["lost"] += 1
        send_to_dashboard("dropped")
        return False
    sock.sendto(data, addr)
    return True

acked     = [False] * N
send_time = [None]  * N
in_flight = set()

print("=" * 70)
print("  SENDER STARTED — SUPER SLOW MODE FOR LEARNING")
print(f"  Total packets : {N}")
print(f"  Delay per packet : {PACKET_DELAY}s")
print(f"  Loss probability : {LOSS_PROBABILITY*100:.0f}%")
print("  Tip: Set Animation Speed to 1× in dashboard")
print("=" * 70)

start_time = time.time()
base = 0

while base < N:
    poll_control()

    effective_window = min(cwnd, receiver_window)
    window_end = min(base + effective_window, N)

    print(f"\n>>> WINDOW [{base}-{window_end-1}]  |  cwnd={cwnd}  ssthresh={ssthresh}  recv_win={receiver_window}")

    for i in range(base, window_end):
        if not acked[i] and i not in in_flight:
            packet = Packet(seq_num=i, data=messages[i], window=effective_window)
            sent = unreliable_send(packet.to_bytes(), SERVER)
            
            if sent:
                send_time[i] = time.time()
                in_flight.add(i)
                stats["sent"] += 1
                print(f"  [SENT] → Packet {i}")
                send_to_dashboard("sent", seq=i)
                time.sleep(PACKET_DELAY)           # Slow individual packets
                
                # Send FEC packet immediately after the last packet in the block
                if i % FEC_K == FEC_K - 1:
                    b_id = i // FEC_K
                    fec_pkt = Packet(seq_num=b_id, data=fec_messages[b_id], window=effective_window, fec=True, fec_block_id=b_id)
                    unreliable_send(fec_pkt.to_bytes(), SERVER)
                    print(f"  [SENT] → FEC Parity Packet for Block {b_id} 🛡️")
                    send_to_dashboard("sent_fec", seq=b_id)

    # Pause after sending window so ACKs can come back visibly
    print("    Waiting for ACKs...")
    time.sleep(WINDOW_PAUSE)

    sock.settimeout(rto)
    try:
        ack_raw, _ = sock.recvfrom(4096)
        ack_pkt = Packet.from_bytes(ack_raw)

        if ack_pkt.ack:
            seq = ack_pkt.seq_num
            receiver_window = max(ack_pkt.window, 1)
            stats["receiver_window"] = receiver_window

            if send_time[seq] is not None:
                rtt_sample = time.time() - send_time[seq]
                update_rtt(rtt_sample)
                send_time[seq] = None
                stats["rto"] = round(rto, 3)
                stats["srtt"] = round(srtt, 3)

            if not acked[seq]:
                acked[seq] = True
                in_flight.discard(seq)
                stats["acked"] += 1
                print(f"  [ACK RECEIVED] ← Packet {seq}  ✅")
                send_to_dashboard("acked", seq=seq)

            # Slide the window
            while base < N and acked[base]:
                base += 1

            # AIMD logic
            if cwnd < ssthresh:
                cwnd = min(cwnd * 2, 16)
                print(f"  [AIMD] Slow Start → cwnd increased to {cwnd}")
            else:
                cwnd = min(cwnd + 1, 16)
                print(f"  [AIMD] Congestion Avoidance → cwnd = {cwnd}")

            stats["cwnd"] = cwnd
            stats["ssthresh"] = ssthresh
            send_to_dashboard("aimd_update")

    except socket.timeout:
        to_retx = [i for i in list(in_flight) if send_time[i] and (time.time() - send_time[i]) >= rto]
        if not to_retx: 
            continue

        print(f"  [TIMEOUT] Retransmitting packets: {to_retx} 🔄")
        stats["retransmitted"] += len(to_retx)

        ssthresh = max(cwnd // 2, 1)
        cwnd = 1
        rto = min(rto * 2, MAX_RTO)
        stats["cwnd"] = cwnd
        stats["ssthresh"] = ssthresh
        stats["rto"] = round(rto, 3)

        print(f"  [AIMD] Loss detected → cwnd reset to 1, ssthresh={ssthresh}")

        send_to_dashboard("timeout", seq=min(to_retx))

        for i in to_retx:
            in_flight.discard(i)
            packet = Packet(seq_num=i, data=messages[i], window=min(cwnd, receiver_window))
            sent = unreliable_send(packet.to_bytes(), SERVER)
            if sent:
                send_time[i] = time.time()
                in_flight.add(i)
                print(f"  [RETRANSMIT] → Packet {i}")
                send_to_dashboard("retransmit", seq=i)
            time.sleep(PACKET_DELAY * 0.8)

# Final summary
elapsed = time.time() - start_time
stats["throughput"] = round(stats["acked"] / elapsed, 2)
send_to_dashboard("complete")

print("\n" + "="*70)
print("  TRANSFER COMPLETE ✅")
print(f"  Sent: {stats['sent']} | ACKed: {stats['acked']} | Lost: {stats['lost']} | Retransmitted: {stats['retransmitted']}")
print(f"  Time taken: {elapsed:.1f} seconds")
print("="*70)

sock.close()
control_sock.close()