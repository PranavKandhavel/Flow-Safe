# FlowSafe: Reliable Transport over UDP

A custom reliable transport protocol built on top of UDP in pure Python. It sends an image file across a deliberately lossy channel and recovers it intact using sliding windows, adaptive retransmission, AIMD congestion control, receiver flow control and XOR forward error correction. A live browser dashboard animates every packet, ACK, drop and recovery.

Built for the Computer Networks Lab (23XW) by B Pavvan Kumaar and Pranav P K.

---

## Motivation

UDP gives no guarantees: packets can be lost, duplicated, corrupted or reordered. This project rebuilds the core ideas behind TCP and modern loss-recovery schemes from first principles, and makes them visible so the protocol behaviour can be observed and explained.

## Features

| Mechanism | Implementation |
|---|---|
| Reliability | Sequence numbers, ACKs and timeout-based retransmission |
| Adaptive timeout | RTT estimation with SRTT and RTTVAR (α = 0.125, β = 0.25); RTO = SRTT + 4·RTTVAR, clamped to 0.2–10 s |
| Sliding window | Effective window = min(congestion window, receiver-advertised window) |
| Congestion control | Slow start (cwnd doubles up to ssthresh), additive increase afterwards (cap 16), and on timeout ssthresh = cwnd/2 and cwnd resets to 1 |
| Flow control | Receiver advertises free buffer space (8 slots) in every ACK |
| Error detection | 2-byte checksum (first 2 bytes of MD5) over the payload |
| Forward error correction | One XOR parity packet per block of 4 data packets; the receiver can rebuild one lost packet per block without retransmission |
| Delayed ACKs | The receiver batches ACKs with a 50 ms timer |
| Loss simulation | Random drop on the sender side, 25% by default, adjustable live from the dashboard |
| Live dashboard | Packets, ACKs, drops, FEC recoveries, cwnd and ssthresh, receiver buffer and an event log |

### Packet format (15-byte header, network byte order)

| Field | Size | Notes |
|---|---|---|
| `seq_num` | 4 B | Data sequence number, or block ID for parity packets |
| `flags` | 1 B | FEC, ACK, SYN, FIN bits |
| `window` | 4 B | Advertised window |
| `fec_block_id` | 4 B | FEC block that the packet belongs to |
| `checksum` | 2 B | First 2 bytes of the payload's MD5 |
| `data` | ≤ 1000 B | Payload chunk |

## Architecture

```mermaid
flowchart LR
    F[sample.bmp] --> S[sender.py<br/>window · RTO · AIMD · FEC encode]
    S -->|UDP :5000<br/>data + parity, simulated loss| R[receiver.py<br/>buffer · FEC decode · delayed ACK]
    R -->|UDP ACK + rwnd| S
    S -->|events UDP :5001| D[dashboard_server.py<br/>HTTP :8080]
    R -->|events UDP :5002| D
    D -->|loss setting, UDP :5003| S
    B[Browser dashboard.html] <-->|/api/events · /api/config| D
```

## Tech stack

Python 3 standard library only (`socket`, `struct`, `hashlib`, `threading`, `http.server`), with an HTML, CSS and JavaScript dashboard. There are no third-party dependencies.

## Project structure

```
Flow-Safe/
├── packet.py            # Packet encoding/decoding and checksum
├── sender.py            # Reliable sender: window, RTO, AIMD, FEC encoding, loss simulation
├── receiver.py          # Receiver: buffering, ACKs, flow control, FEC recovery
├── dashboard_server.py  # HTTP + UDP bridge for the live dashboard
├── dashboard.html       # Dashboard UI
├── make_bmp.py          # Generates the sample.bmp test payload
└── sample.bmp / .png    # Test payload
```

## Running it

Requires Python 3.8+. Open three terminals in the project folder:

```bash
python dashboard_server.py   # 1. dashboard at http://localhost:8080
python receiver.py           # 2. receiver on UDP port 5000
python sender.py             # 3. starts the transfer
```

Optionally regenerate the payload with `python make_bmp.py`. All sockets bind to `localhost`, so nothing is exposed to the network. The pacing delays in `sender.py` are deliberately slow for demonstration.

No environment variables are needed. Ports and protocol constants are defined at the top of each script.

## Testing

There are no automated tests yet. Verification is manual: run a transfer and use the dashboard to confirm that drops are retransmitted or FEC-recovered and the image arrives intact.

## Team

FlowSafe is a collaborative project by **B Pavvan Kumaar** and **Pranav P K**; both developers contributed to its design and implementation. The code was published to this repository as a single commit.

## Limitations and future work

- `Packet.from_bytes` does not check the datagram length, so a truncated packet could raise an exception in the receiver.
- The 2-byte truncated MD5 checks integrity only; it is not a security measure.
- Retransmission is timeout-based only; there is no fast retransmit on duplicate ACKs, and there is no connection handshake or teardown.
- Single sender and receiver on localhost, with simulated loss only.
- Planned: unit tests for packet encoding and FEC recovery, fast retransmit, length validation, and throughput and recovery measurements under different loss rates.

## License

No license has been chosen yet, so all rights are reserved by default.
