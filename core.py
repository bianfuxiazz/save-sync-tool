"""存档格式核心库：ASAV / larp 容器 / PS5 容器 的全部转换逻辑

摸清的全部规律（2026-12-06 实测验证）：
--------------------------------------------------------------------------
larp 容器目录:
    <saves>/<user>/<config>/<槽位名>~<FNV1a64(槽位名)>/v<N>/
        0         ASAV 本体
        1         296 字节容器头
        manifest  4 个长度前缀字符串

ASAV 头 (0x170 = 368 字节):
    0x00  "ASAV"
    0x04  版本号         PS5=1, larp 必须=2
    0x08  类型           1=存档
    0x0C  子类型         3
    0x10  头部区长度     384
    0x14  实际头长       368
    0x18  packed 长度
    0x1C  unpacked 长度
    0x20  时间戳 (u64)
    0x28  显示名 UTF-16 (0x100 字节)
    0x128 槽位名 ASCII (0x28 字节)
    0x154 进度区 (原样保留)
    0x15C 槽位号 (u32)
    0x160 ASAV 校验
    0x168 文件总长

296 字节容器头:
    0x00  = 6                      容器版本
    0x04  = 数据长度
    0x08  = T1 = jenkins(data, seed=0)
    0x0C  = T2 = 链式 hash
    0x10  = 时间戳     <- data[0x20:0x28]
    0x18  = 进度       <- data[0x154:0x158]
    0x1C  = 8字节      <- data[0x18:0x20]
    0x24  = 显示名     <- data[0x28:0x128]

hash 算法 (Jenkins one-at-a-time, 有符号字节, 尾部 *0x8001):
    h = seed
    for b in data:
        s = b - 256 if b >= 0x80 else b
        h = (h + s) & 0xFFFFFFFF
        h = (h + (h << 10)) & 0xFFFFFFFF
        h ^= h >> 6
    h = (h * 9) & 0xFFFFFFFF
    h ^= h >> 11
    h = (h * 0x8001) & 0xFFFFFFFF

ASAV 校验: hash(头[0:0x170] 且 0x160..0x164 清零, seed=0x4bf672ed)
"""
import struct
from pathlib import Path

MAGIC = b"ASAV"
FILE_HEADER = 0x170
CONTAINER_HEADER = 0x128
CONTAINER_KIND = 6
MANUAL_SLOTS = 15
AUTOSAVE_SLOT = 15
BLOBS = ("Save Game Data", "Save Game Header")
MAX_SAVE = 16 << 20


# ---------------------------------------------------------------- hash
def hash_(data, seed=0):
    """游戏用的 hash：Jenkins one-at-a-time，有符号字节，尾部 *0x8001"""
    h = seed & 0xFFFFFFFF
    for b in data:
        s = b - 256 if b >= 0x80 else b
        h = (h + s) & 0xFFFFFFFF
        h = (h + (h << 10)) & 0xFFFFFFFF
        h ^= h >> 6
    h = (h * 9) & 0xFFFFFFFF
    h ^= h >> 11
    h = (h * 0x8001) & 0xFFFFFFFF
    return h & 0xFFFFFFFF


def asav_check(head):
    """ASAV 自身的校验（0x160）"""
    t = bytearray(head[:FILE_HEADER])
    t[0x160:0x164] = b"\x00\x00\x00\x00"
    return hash_(bytes(t), 0x4BF672ED)


def header_check(h):
    """296 字节容器头自己的校验（0x0C）"""
    seed = 0
    for at, ln in ((0x10, 8), (0x24, 0x100), (0x18, 4), (0x1C, 4), (0x20, 4), (8, 4)):
        seed = hash_(h[at:at + ln], seed)
    return seed


def fnv1a64(name):
    h = 0xCBF29CE484222325
    for b in name.encode():
        h = ((h ^ b) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return f"{h:016x}"


# ---------------------------------------------------------------- 读 ASAV
def asav_info(data):
    """解析一份 ASAV 的元信息"""
    if len(data) < FILE_HEADER or data[:4] != MAGIC:
        raise ValueError("不是 ASAV 文件")
    u32 = lambda o: struct.unpack_from("<I", data, o)[0]
    return {
        "version": u32(0x04),
        "kind": u32(0x08),
        "slot_name": data[0x128:0x150].split(b"\x00")[0].decode("latin1", "ignore"),
        "slot_num": u32(0x15C),
        "timestamp": struct.unpack_from("<Q", data, 0x20)[0],
        "progress": struct.unpack_from("<f", data, 0x158)[0],
        "size": len(data),
        "title": title_of(data),
        "valid_check": asav_check(data) == u32(0x160),
    }


def title_of(data):
    units = []
    for i in range(0x28, 0x128, 2):
        u = struct.unpack_from("<H", data, i)[0]
        if u == 0:
            break
        units.append(u)
    return "".join(chr(u) for u in units)


def check_save(data):
    """照 ScarlettPort 的 check()，返回错误信息或 None"""
    if len(data) < FILE_HEADER or data[:4] != MAGIC:
        return "不是可读存档（开头不是 ASAV）"
    if struct.unpack_from("<I", data, 0x168)[0] != len(data):
        return "存档不完整（拷贝时游戏还在写入）"
    if struct.unpack_from("<I", data, 0x08)[0] != 1:
        return "这是设置/档案文件，不是存档槽"
    return None


# ---------------------------------------------------------------- 转换
def to_larp(data, slot_name=None, slot_num=None, version=2):
    """PS5 的 ASAV -> larp 用的 ASAV（改版本号 + 槽位，重算 ASAV 校验）"""
    b = bytearray(data)
    struct.pack_into("<I", b, 0x04, version)
    if slot_name is not None:
        b[0x128:0x150] = slot_name.encode("latin1")[:0x28].ljust(0x28, b"\x00")
    if slot_num is not None:
        struct.pack_into("<I", b, 0x15C, slot_num)
    struct.pack_into("<I", b, 0x160, asav_check(bytes(b)))
    return bytes(b)


def to_ps5(data, slot_name=None, slot_num=None):
    """larp 的 ASAV -> PS5 用的 ASAV（版本号改回 1，重算校验）"""
    return to_larp(data, slot_name, slot_num, version=1)


def build_header(data):
    """由 ASAV 生成 296 字节容器头"""
    h = bytearray(CONTAINER_HEADER)
    struct.pack_into("<I", h, 0x00, CONTAINER_KIND)
    struct.pack_into("<I", h, 0x04, len(data))
    struct.pack_into("<I", h, 0x08, hash_(data, 0))
    h[0x10:0x18] = data[0x20:0x28]
    h[0x18:0x1C] = data[0x154:0x158]
    h[0x1C:0x24] = data[0x18:0x20]
    h[0x24:0x124] = data[0x28:0x128]
    struct.pack_into("<I", h, 0x0C, header_check(bytes(h)))
    return bytes(h)


def build_manifest(name):
    out = b""
    for s in (name, name) + BLOBS:
        e = s.encode()
        out += struct.pack("<I", len(e)) + e
    return out


# ---------------------------------------------------------------- larp 容器读写
def list_larp_slots(saves_dir):
    """列出 larp 存档目录里的所有槽位"""
    saves_dir = Path(saves_dir)
    out = []
    if not saves_dir.exists():
        return out
    for d in sorted(saves_dir.iterdir()):
        if not d.is_dir() or "~" not in d.name:
            continue
        name = d.name.split("~")[0]
        versions = sorted([p for p in d.iterdir() if p.is_dir() and p.name.startswith("v")],
                          key=lambda p: int(p.name[1:]) if p.name[1:].isdigit() else 0)
        if not versions:
            continue
        v = versions[-1]
        f0 = v / "0"
        if not f0.exists():
            continue
        try:
            data = f0.read_bytes()
            info = asav_info(data)
        except Exception:
            continue
        info["container"] = d
        info["version_dir"] = v
        info["is_autosave"] = name == f"SARC{AUTOSAVE_SLOT:04d}"
        out.append(info)
    return out


def write_larp_slot(saves_dir, slot_num, data):
    """把 ASAV 写成 larp 容器（自动找下一个版本号）"""
    saves_dir = Path(saves_dir)
    name = f"SARC{slot_num:04d}"
    container = saves_dir / f"{name}~{fnv1a64(name)}"
    data = to_larp(data, name, slot_num)
    hdr = build_header(data)

    versions = []
    if container.exists():
        versions = [int(p.name[1:]) for p in container.iterdir()
                    if p.is_dir() and p.name.startswith("v") and p.name[1:].isdigit()]
    nextv = max(versions, default=0) + 1

    staged = container / f"v{nextv}.new"
    if staged.exists():
        import shutil
        shutil.rmtree(staged)
    staged.mkdir(parents=True)
    (staged / "0").write_bytes(data)
    (staged / "1").write_bytes(hdr)
    (staged / "manifest").write_bytes(build_manifest(name))
    final = container / f"v{nextv}"
    if final.exists():
        import shutil
        shutil.rmtree(final)
    staged.rename(final)
    return container, nextv


def read_larp_slot(saves_dir, slot_name):
    """读一个 larp 槽位的 ASAV"""
    saves_dir = Path(saves_dir)
    d = saves_dir / f"{slot_name}~{fnv1a64(slot_name)}"
    if not d.exists():
        raise FileNotFoundError(f"没有槽位 {slot_name}")
    versions = sorted([p for p in d.iterdir() if p.is_dir() and p.name.startswith("v")],
                      key=lambda p: int(p.name[1:]) if p.name[1:].isdigit() else 0)
    if not versions:
        raise FileNotFoundError(f"{slot_name} 没有已完成的版本")
    return (versions[-1] / "0").read_bytes()
