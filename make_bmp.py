import struct

def create_bmp(filename, width, height):
    # A 24-bit uncompressed BMP image.
    row_size = (width * 3 + 3) & ~3 # Pad to multiple of 4 bytes
    filesize = 54 + row_size * height
    header = b'BM' + struct.pack('<IHHIIIIHHIIIIII', filesize, 0, 0, 54, 40, width, height, 1, 24, 0, row_size * height, 2835, 2835, 0, 0)
    
    with open(filename, 'wb') as f:
        f.write(header)
        for y in range(height):
            for x in range(width):
                # Make a cool rainbow gradient!
                r = int((x / width) * 255)
                g = int((y / height) * 255)
                b = int(((x+y) / (width+height)) * 255)
                f.write(struct.pack('<BBB', b, g, r))
            
            # Padding
            padding = row_size - (width * 3)
            f.write(b'\x00' * padding)

# Size calculation: 
# width 80 -> row_size = 240
# height 99 -> 99 * 240 = 23760. 
# Total size: 23760 + 54 = 23814 bytes.
# 23814 bytes // 1000 = 23 chunks + 1 partial chunk = exactly 24 packets! (Beautiful 6x4 grid)
create_bmp('sample.bmp', 80, 99)
print("Created sample.bmp!")
