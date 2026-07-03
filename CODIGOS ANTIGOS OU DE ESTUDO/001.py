import ctypes
import struct

bytes_falso = struct.pack("ffi",10.5,120.7,12)

print(bytes_falso)

class Physics(ctypes.Structure):
    _fields_ = [
        ("speed", ctypes.c_float),
        ("rpm",   ctypes.c_float),
        ("gear",  ctypes.c_int),
    ]

dados = Physics.from_buffer_copy(bytes_falso)

print(dados.speed)
print(dados.rpm)
print(dados.gear)
