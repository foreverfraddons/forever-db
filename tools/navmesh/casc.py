import ctypes, struct, os
lib = ctypes.CDLL(os.path.expanduser("~/work/CascLib/build/libcasc.so"))
H = ctypes.c_void_p
lib.CascOpenStorage.argtypes = [ctypes.c_char_p, ctypes.c_uint32, ctypes.POINTER(H)]
lib.CascOpenStorage.restype = ctypes.c_bool
lib.CascOpenFile.argtypes = [H, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.POINTER(H)]
lib.CascOpenFile.restype = ctypes.c_bool
lib.CascGetFileSize.argtypes = [H, ctypes.POINTER(ctypes.c_uint32)]
lib.CascGetFileSize.restype = ctypes.c_uint32
lib.CascReadFile.argtypes = [H, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32)]
lib.CascReadFile.restype = ctypes.c_bool
lib.CascCloseFile.argtypes = [H]
lib.GetCascError.restype = ctypes.c_uint32
class Storage:
    def __init__(self, path, product):
        self.h = H()
        if not lib.CascOpenStorage((path + "*" + product).encode(), 0xFFFFFFFF, ctypes.byref(self.h)):
            raise RuntimeError("open storage failed, error %d" % lib.GetCascError())
    def read(self, fid):
        f = H()
        if not lib.CascOpenFile(self.h, ctypes.c_void_p(fid), 0xFFFFFFFF, 3, ctypes.byref(f)):
            return None
        size = lib.CascGetFileSize(f, None)
        buf = ctypes.create_string_buffer(size)
        got = ctypes.c_uint32()
        ok = lib.CascReadFile(f, buf, size, ctypes.byref(got))
        lib.CascCloseFile(f)
        return buf.raw[:got.value] if ok else None
def chunks(data):
    i = 0
    while i + 8 <= len(data):
        tag = data[i:i+4][::-1].decode("latin1"); n = struct.unpack_from("<I", data, i + 4)[0]
        yield tag, data[i + 8:i + 8 + n]
        i += 8 + n
TILE = 1600.0 / 3.0          # yards per ADT tile
CHUNK = TILE / 16.0          # yards per MCNK chunk
def maid(wdt):
    for tag, body in chunks(wdt):
        if tag == "MAID":
            out = {}
            for i in range(4096):
                root = struct.unpack_from("<I", body, i * 32)[0]
                if root: out[(i % 64, i // 64)] = root     # (x, y) of map_x_y
            return out
    return {}
def adt(data):
    """-> list of chunks: { 'x': north world X, 'y': world Y, 'z': base, 'h': 145 heights, 'holes': int, 'water': (min,max) or None }"""
    out, mh2o = [], None
    for tag, body in chunks(data):
        if tag == "MCNK":
            ix, iy = struct.unpack_from("<II", body, 4)
            holes = struct.unpack_from("<I", body, 0x3C)[0]
            px, py, pz = struct.unpack_from("<fff", body, 0x68)
            h = None
            for t2, b2 in chunks(body[128:]):
                if t2 == "MCVT": h = struct.unpack_from("<145f", b2, 0)
            out.append({ "ix": ix, "iy": iy, "x": px, "y": py, "z": pz, "h": h, "holes": holes, "water": None })
        elif tag == "MH2O":
            mh2o = body
    if mh2o and len(out) == 256:
        for c in range(256):
            off_inst, layers, off_attr = struct.unpack_from("<III", mh2o, c * 12)
            if layers and off_inst:
                lo, hi = 1e9, -1e9
                for l in range(layers):
                    o = off_inst + l * 24
                    ltype, lvlformat, minh, maxh = struct.unpack_from("<HHff", mh2o, o)
                    lo, hi = min(lo, minh), max(hi, maxh)
                out[c]["water"] = (lo, hi)
    return out
