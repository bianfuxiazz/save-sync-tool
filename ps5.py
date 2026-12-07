"""PS5 侧通信：FTP + garlic-savemgr HTTP API

PS5 上跑着 garlic-savemgr（端口 8082），提供：
    GET  /api/users                    用户列表
    GET  /api/saves                    所有存档
    GET  /api/db_titles?uid=<uid>      游戏列表
    GET  /api/mount?idx=<i>            挂载存档并解密 -> /data/mount_sd
    GET  /api/unmount                  卸载
    GET  /api/export_title_dec?title_id=<tid>   导出解密 zip
    POST /api/create_pfs?size=<n>      创建空白 PFS
    POST /api/upload_file?name=<p>     上传文件
    GET  /api/import_finish?uid=<uid>  完成导入
"""
import io
import json
import zipfile
import urllib.request
import urllib.parse
from pathlib import Path

PS5_HOST_DEFAULT = "192.168.1.100"
PS5_HTTP_PORT = 8082
PS5_FTP_PORT = 2121
TITLE_ID = "PPSA38500"


class PS5Error(RuntimeError):
    pass


class PS5:
    def __init__(self, host=PS5_HOST_DEFAULT, http_port=PS5_HTTP_PORT, ftp_port=PS5_FTP_PORT):
        self.host = host
        self.http_port = http_port
        self.ftp_port = ftp_port
        self.base = f"http://{host}:{http_port}"

    # ------------------------------------------------------------ HTTP
    def _req(self, path, data=None, timeout=30, raw=False):
        url = f"{self.base}{path}"
        req = urllib.request.Request(url, data=data)
        handler = urllib.request.ProxyHandler({})
        opener = urllib.request.build_opener(handler)
        with opener.open(req, timeout=timeout) as r:
            body = r.read()
        if raw:
            return body
        try:
            return json.loads(body)
        except Exception:
            return {"raw": body[:200]}

    def status(self):
        return self._req("/api/status")

    def users(self):
        return self._req("/api/users").get("users", [])

    def saves(self):
        return self._req("/api/saves").get("saves", [])

    def titles(self, uid):
        return self._req(f"/api/db_titles?uid={urllib.parse.quote(uid)}").get("titles", [])

    def usb_list(self):
        return self._req("/api/usb_list").get("usb", [])

    # ------------------------------------------------------------ 导出
    def export_decrypted(self, title_id=TITLE_ID, timeout=180):
        """导出该游戏全部解密存档，返回 zip 字节"""
        return self._req(f"/api/export_title_dec?title_id={urllib.parse.quote(title_id)}",
                         timeout=timeout, raw=True)

    def extract_saves(self, zip_bytes):
        """从 zip 里取出各存档的明文 ASAV，返回 {槽位名: 字节}"""
        out = {}
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
            for n in z.namelist():
                base = n.split("/")[-1]
                if base.startswith("SARC") and len(base) == 8 and base[4:].isdigit():
                    out[base] = z.read(n)
        return out

    # ------------------------------------------------------------ 挂载
    def mount(self, idx):
        return self._req(f"/api/mount?idx={idx}")

    def unmount(self):
        try:
            return self._req("/api/unmount")
        except Exception:
            return None

    def read_mounted(self, name):
        """挂载后从 FTP 读 /data/mount_sd/<name>"""
        import ftplib
        f = ftplib.FTP()
        f.connect(self.host, self.ftp_port, timeout=15)
        f.login()
        buf = []
        try:
            f.retrbinary(f"RETR /data/mount_sd/{name}", buf.append)
        finally:
            f.close()
        return b"".join(buf)

    # ------------------------------------------------------------ 导入
    def import_files(self, files, uid, total_size=None):
        """把 {相对路径: 字节} 写回 PS5 成一个存档

        流程：create_pfs -> upload_file * n -> import_finish
        """
        if total_size is None:
            total_size = sum(len(v) for v in files.values())
        # PFS 镜像给点余量
        size = max(total_size + (1 << 20), 4 << 20)
        r = self._req(f"/api/create_pfs?size={size}", timeout=120)
        if not r.get("ok", True) and r.get("error"):
            raise PS5Error(f"create_pfs 失败: {r['error']}")

        for rel, blob in files.items():
            # 分段上传，避免一次性大 body
            r = self._upload_file(rel, blob, timeout=180)
            if r.get("error"):
                raise PS5Error(f"上传 {rel} 失败: {r['error']}")

        r = self._req(f"/api/import_finish?uid={urllib.parse.quote(uid)}", timeout=180)
        if r.get("error"):
            r2 = self._req(f"/api/import_finish?uid={urllib.parse.quote(uid)}&force=1", timeout=180)
            if r2.get("error"):
                raise PS5Error(f"import_finish 失败: {r2['error']}")
            return r2
        return r

    def _upload_file(self, name, blob, timeout=180, chunk=1 << 20):
        """上传单个文件。小文件一次 POST，大文件分段"""
        q = urllib.parse.quote(name)
        if len(blob) <= chunk * 8:
            return self._req(f"/api/upload_file?name={q}", data=blob, timeout=timeout)
        # 分段：先告知总量，再逐块 append
        total = len(blob)
        sent = 0
        first = True
        while sent < total:
            part = blob[sent:sent + chunk]
            if first:
                p = f"/api/upload_file?name={q}&size={total}"
                first = False
            else:
                p = f"/api/upload_file?name={q}&append=1"
            r = self._req(p, data=part, timeout=timeout)
            if r.get("error"):
                return r
            sent += len(part)
        return {"ok": True}
