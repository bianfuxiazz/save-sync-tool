"""两端同步的核心逻辑"""
import json
import shutil
from datetime import datetime
from pathlib import Path

import core
import ps5

HERE = Path(__file__).parent
CONFIG_FILE = HERE / "config.json"
EXAMPLE_FILE = HERE / "config.example.json"


def load_config():
    """读 config.json；没有就用示例值"""
    src = CONFIG_FILE if CONFIG_FILE.exists() else EXAMPLE_FILE
    if not src.exists():
        raise SystemExit("缺少配置文件。请把 config.example.json 复制为 config.json 并填写。")
    return json.loads(src.read_text(encoding="utf-8"))


def _stamp():
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def paths():
    """解析出存档目录与备份目录"""
    cfg = load_config()
    saves = Path(cfg["larp"]["saves_dir"])
    bk = Path(cfg["backup_dir"])
    if not bk.is_absolute():
        bk = HERE / bk
    return cfg, saves, bk


def backup_larp():
    """备份 larp 整个 saves 目录"""
    cfg, saves, bk = paths()
    if not saves.exists():
        raise RuntimeError(f"存档目录不存在: {saves}\n请检查 config.json 的 larp.saves_dir")
    bk.mkdir(parents=True, exist_ok=True)
    dst = bk / f"larp-{_stamp()}"
    shutil.copytree(saves, dst)
    return dst


def _client():
    cfg = load_config()
    return ps5.PS5(cfg["ps5"]["host"],
                   cfg["ps5"].get("http_port", 8082),
                   cfg["ps5"].get("ftp_port", 2121))


def snapshot():
    """两端存档快照，供界面显示"""
    cfg, saves, _ = paths()
    title_id = cfg.get("title_id", "PPSA38500")
    out = {"larp": [], "ps5": [], "error": None, "saves_dir": str(saves)}

    for s in core.list_larp_slots(saves):
        out["larp"].append({
            "slot": s["slot_name"],
            "num": s["slot_num"],
            "title": s["title"],
            "progress": round(s["progress"], 2),
            "size": s["size"],
            "time": datetime.fromtimestamp(s["timestamp"]).strftime("%m-%d %H:%M") if s["timestamp"] else "-",
            "autosave": s["is_autosave"],
            "ok": s["valid_check"],
        })

    try:
        p = _client()
        for name, blob in p.extract_saves(p.export_decrypted(title_id)).items():
            info = core.asav_info(blob)
            out["ps5"].append({
                "slot": name,
                "num": info["slot_num"],
                "title": info["title"],
                "progress": round(info["progress"], 2),
                "size": len(blob),
                "time": datetime.fromtimestamp(info["timestamp"]).strftime("%m-%d %H:%M") if info["timestamp"] else "-",
                "autosave": False,
                "version": info["version"],
            })
    except Exception as e:
        out["error"] = f"PS5 连接失败: {e}"

    out["larp"].sort(key=lambda x: x["num"])
    out["ps5"].sort(key=lambda x: x["num"])
    return out


def ps5_to_larp(slot_name, target_num=None):
    """从 PS5 拉取指定槽位，写进 larp"""
    cfg, saves, _ = paths()
    title_id = cfg.get("title_id", "PPSA38500")
    p = _client()

    blob = p.extract_saves(p.export_decrypted(title_id)).get(slot_name)
    if blob is None:
        raise RuntimeError(f"PS5 上找不到 {slot_name}")

    bk = backup_larp()
    if target_num is None:
        target_num = int(slot_name[4:])

    container, v = core.write_larp_slot(saves, target_num, blob)
    info = core.asav_info((container / f"v{v}" / "0").read_bytes())
    return {
        "message": f'已从 PS5 导入「{info["title"]}」到槽位 {target_num + 1}（版本 v{v}）',
        "backup": str(bk),
        "title": info["title"],
        "progress": round(info["progress"], 2),
        "slot": f"SARC{target_num:04d}",
    }


def larp_to_ps5(slot_name, uid=None):
    """把 larp 的某个槽位推回 PS5"""
    cfg, saves, _ = paths()
    p = _client()
    if uid is None:
        users = p.users()
        if not users:
            raise RuntimeError("PS5 上没有用户")
        uid = users[0]["id"]

    data = core.read_larp_slot(saves, slot_name)
    info = core.asav_info(data)

    num = info["slot_num"]
    ps5_blob = core.to_ps5(data, slot_name, num)

    # 组包：SARC00xx + sce_sys 三个文件
    files = {slot_name: ps5_blob}
    try:
        import io
        import zipfile
        z = p.export_decrypted(cfg.get("title_id", "PPSA38500"))
        with zipfile.ZipFile(io.BytesIO(z)) as zf:
            for n in zf.namelist():
                base = n.split("/")[-1]
                if "sce_sys/" in n and base in ("param.sfo", "keystone", "icon0.png"):
                    files[f"sce_sys/{base}"] = zf.read(n)
    except Exception:
        pass

    r = p.import_files(files, uid)
    return {
        "message": f'已推送「{info["title"]}」到 PS5 槽位 {num + 1}',
        "title": info["title"],
        "progress": round(info["progress"], 2),
        "slot": slot_name,
        "raw": r,
    }
