import struct
import hashlib

class Packet:
    def __init__(self, seq_num, data, ack=False, syn=False, fin=False, window=4, fec=False, fec_block_id=0):
        self.seq_num = seq_num
        self.data = data
        self.ack = ack
        self.syn = syn
        self.fin = fin
        self.window = window
        self.fec = fec
        self.fec_block_id = fec_block_id
        if self.data is None:
            self.data = b""
        self.checksum = self.calculate_checksum()

    def calculate_checksum(self):
        return hashlib.md5(self.data).digest()[:2]

    def to_bytes(self):
        flags = (self.fec << 3) | (self.ack << 2) | (self.syn << 1) | self.fin
        header = struct.pack("!IBII2s", self.seq_num, flags, self.window, self.fec_block_id, self.checksum)
        return header + self.data

    @staticmethod
    def from_bytes(raw_bytes):
        header_size = struct.calcsize("!IBII2s")
        seq_num, flags, window, fec_block_id, checksum = struct.unpack("!IBII2s", raw_bytes[:header_size])
        data = raw_bytes[header_size:]
        fec = bool(flags & 0b1000)
        ack = bool(flags & 0b0100)
        syn = bool(flags & 0b0010)
        fin = bool(flags & 0b0001)
        packet = Packet(seq_num, data, ack, syn, fin, window, fec, fec_block_id)
        packet.checksum = checksum
        return packet

    def is_corrupted(self):
        return self.checksum != self.calculate_checksum()

    def __str__(self):
        return ("Packet [seq=" + str(self.seq_num) +
                ", ack=" + str(self.ack) +
                ", fec=" + str(self.fec) +
                ", window=" + str(self.window) +
                ", fec_block=" + str(self.fec_block_id) +
                ", data=" + str(self.data[:20]) + "...]")
