import ctypes
import struct
import mmap

bytes_falso = struct.pack("ffi",10.5,120.7,12)
class Physics(ctypes.Structure):
    _fields_ = [
        ("speed", ctypes.c_float),
        ("rpm",   ctypes.c_float),
        ("gear",  ctypes.c_int),
    ]

with open("dados.bin","wb") as f:
    f.write(bytes_falso)

with open("dados.bin","rb") as f:
    with mmap.mmap(f.fileno(), length = 0, access = mmap.ACCESS_READ) as memoria:
        bytes_lidos = memoria[:]

dados =  Physics.from_buffer_copy(bytes_lidos)

print(dados.rpm)
print(dados.gear)
print(dados.speed)
