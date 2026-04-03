# Custom Reliable Transport Protocol over UDP
### Team: B Pavvan Kumaar (24pw08) | Pranav P K
### Subject: Computer Networks Lab – 23XW

---

## What This Project Does
Implements a custom reliable transport protocol on top of UDP with:
- Sequence numbers & ACK-based retransmission
- Checksum-based corruption detection
- Sliding window mechanism
- Flow control (receiver-advertised window)
- Congestion control using AIMD

---

## Project Structure
```
transport_project/
├── packet.py           → Packet structure (seq, checksum, flags, window)
├── sender.py           → Reliable sender (all protocol features)
├── receiver.py         → Reliable receiver with buffer management
├── dashboard_server.py → HTTP + UDP server for live dashboard
├── dashboard.html      → Visual dashboard UI
└── README.md           → This file
```

---

## How to Run

### Step 1 — Open 3 terminals in this folder

### Terminal 1 — Start Dashboard Server
```
python dashboard_server.py
```
Then open browser at: http://localhost:8080

### Terminal 2 — Start Receiver
```
python receiver.py
```

### Terminal 3 — Start Sender
```
python sender.py
```

Watch the dashboard animate live!

---

## What You'll See in the Dashboard
- Packets flying from sender to receiver
- ACKs flying back
- Dropped packets falling (20% loss simulated)
- AIMD congestion window growing and shrinking
- Receiver buffer filling up
- Live event log with every protocol event

---

## Protocol Details

| Feature | Implementation |
|---|---|
| Packet Format | seq_num (4B) + flags (1B) + window (4B) + checksum (2B) + data |
| Checksum | MD5 first 2 bytes |
| Retransmission | Timeout-based (2 seconds) |
| Window | Sliding window with AIMD |
| Flow Control | Receiver advertises remaining buffer in every ACK |
| Congestion Control | AIMD: slow start → congestion avoidance → multiplicative decrease |
| Loss Simulation | 20% random packet drop |
