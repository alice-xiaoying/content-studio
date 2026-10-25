# -*- coding: utf-8 -*-
"""外链 URL 安全校验（休整批 A1，P0：内容匠图片代理 SSRF 防护下沉）

背景（三 Agent 审查实锤）：主 app 的 `/api/contentcraft/proxy-image` 与批量导入下载
只校验 http(s) 前缀，而插件侧（ContentCraft）有 `assertSafeRemoteUrl`——同一功能两侧
防护不对称，主 app 侧可被恶意文章里的图片 URL 利用来探测/回读本机服务
（127.0.0.1:8188 ComfyUI、3001、9899 等）。

本模块提供三道防线（DSH 讨论强化的三个坑全部落实）：
  1. **预检**：协议白名单 + hostname 解析后的 IP 不得落入内网/回环/链路本地段；
  2. **重定向**：调用方必须 `follow_redirects=False` 并走 `safe_get()` 手工循环——
     httpx 内部跟随重定向时 `is_safe_remote_url` 没有拦截点（纯预检=假修，DSH 原话）；
     每跳复检 + 跳数上限 + https→http 降级拒绝；
  3. **双入口**：`proxy_image()` 与 `download_one()`（批量导入）都必须过 `safe_get()`。

已知残余风险（与插件侧同级，记档不假修）：DNS rebinding（TOCTOU）——预检解析与实际
连接的两次 DNS 查询之间记录可被更换。彻底防御需在 httpx transport 层绑定已校验 IP，
复杂度远大于收益（本服务监听本机、利用前提是攻击者已能构造文章内容），后续如需提升
可在 `safe_get` 里换 `httpx.HTTPTransport(local_address=...)` 方案。
"""
from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urljoin, urlparse

# 后端允许自己去取的内网/特殊段（探测即拒绝）
_BLOCKED_NETS = tuple(ipaddress.ip_network(n) for n in (
    "0.0.0.0/8",        # "本机"通配
    "10.0.0.0/8",       # 私有
    "100.64.0.0/10",    # CGNAT
    "127.0.0.0/8",      # 回环
    "169.254.0.0/16",   # 链路本地（云元数据 169.254.169.254）
    "172.16.0.0/12",    # 私有
    "192.0.0.0/24",     # IETF 协议分配
    "192.168.0.0/16",   # 私有
    "198.18.0.0/15",    # 基准测试
    "224.0.0.0/4",      # 组播
    "240.0.0.0/4",      # 保留
    "::/128",           # 未指定
    "::1/128",          # 回环
    "fc00::/7",         # ULA
    "fe80::/10",        # 链路本地
    "::ffff:0:0/96",    # IPv4-mapped（见 _ip_is_blocked 的递归，双保险）
    "64:ff9b::/96",     # NAT64：64:ff9b::7f00:1 == 127.0.0.1
))

# 微信文章域名（导入链路共用一套判断，避免"一处精确一处子串"的分叉）
WECHAT_HOST = "mp.weixin.qq.com"


def is_wechat_url(url: str) -> bool:
    """hostname 精确匹配（含子域）。**不要**用 `"mp.weixin.qq.com" in url` 子串判断——
    `http://mp.weixin.qq.com.evil.com/` 会命中，等于让后端直连攻击者主机。"""
    try:
        host = (urlparse(url or "").hostname or "").lower()
    except Exception:
        return False
    return host == WECHAT_HOST or host.endswith("." + WECHAT_HOST)

MAX_REDIRECTS = 3
_TIMEOUT = 20
# 单次抓取允许的最大响应体（默认 40MB，够 4K 图与整页 HTML；防"恶意大文件把内存吃爆"）
MAX_BYTES_DEFAULT = 40 * 1024 * 1024


class UnsafeURLError(Exception):
    """URL 未通过 SSRF 预检/重定向复检（路由层转 400 可读错误）"""


def _ip_is_blocked(ip_text: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_text)
    except ValueError:
        return True  # 解析不出的地址按拒绝处理
    # IPv4-mapped IPv6（::ffff:127.0.0.1）必须拆出来按 v4 规则判：
    #   `ip in IPv4Network` 对 v6 恒 False，而 v6 的 is_loopback/is_private 对映射地址
    #   在部分 Python 版本上不成立 → 会漏（实测 8010 端口上的 [::ffff:127.0.0.1] 被判安全）。
    # 注：Windows 默认 IPV6_V6ONLY=1 时连不出去，但 Linux/容器默认双栈能打到 v4 回环，必须修。
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return _ip_is_blocked(str(ip.ipv4_mapped))
    if ip.is_link_local or ip.is_unspecified or ip.is_multicast or ip.is_reserved:
        return True
    if ip.is_loopback or ip.is_private:
        return True
    return any(ip in net for net in _BLOCKED_NETS)


def _host_ips(host: str) -> list[str]:
    """hostname → 全部解析 IP（IPv4/IPv6）。解析失败抛 UnsafeURLError。"""
    infos = socket.getaddrinfo(host, None)
    ips = []
    for info in infos:
        addr = info[4][0]
        # IPv6 带作用域后缀（%eth0）时剥掉再校验
        ips.append(addr.split("%")[0])
    return ips


def is_safe_remote_url(url: str) -> tuple[bool, str]:
    """(ok, reason)。协议白名单 + host 解析 IP 全部公网才放行。"""
    try:
        p = urlparse(url or "")
    except Exception:
        return False, "URL 解析失败"
    if p.scheme not in ("http", "https"):
        return False, f"协议不允许：{p.scheme or '(空)'}"
    host = p.hostname
    if not host:
        return False, "URL 缺少主机名"
    # 字面量 IP / 域名都走解析（域名对内网名如 localhost 也能解析出来）
    try:
        ips = _host_ips(host)
    except socket.gaierror as e:
        return False, f"域名解析失败：{host}（{e}）"
    except Exception as e:
        return False, f"地址校验异常：{e}"
    for ip in ips:
        if _ip_is_blocked(ip):
            return False, f"地址 {ip} 属于内网/回环/保留段，已拒绝（{host}）"
    return True, "ok"


async def safe_get(url: str, headers: dict | None = None, max_redirects: int = MAX_REDIRECTS,
                   max_bytes: int = MAX_BYTES_DEFAULT):
    """带 SSRF 防护的 GET：预检 + 禁内部跟随 + 手工重定向循环（每跳复检）+ 响应体上限。

    返回 httpx.Response（已 raise_for_status 由调用方决定；本函数只保证「连上了」）。
    用法：
        resp = await safe_get(url, headers={...})
    抛 UnsafeURLError（预检/复检失败、跳数超限、或响应体超过 max_bytes）。
    """
    import httpx  # 延迟 import，模块可被无 httpx 环境单测

    cur = (url or "").strip()
    if not cur:
        raise UnsafeURLError("URL 为空")
    seen = 0
    async with httpx.AsyncClient(timeout=_TIMEOUT, follow_redirects=False) as client:
        while True:
            ok, why = is_safe_remote_url(cur)
            if not ok:
                raise UnsafeURLError(why)
            resp = await client.get(cur, headers=headers or {})
            if resp.is_redirect:
                seen += 1
                if seen > max_redirects:
                    raise UnsafeURLError(f"重定向超过 {max_redirects} 跳，已拒绝")
                loc = resp.headers.get("location") or ""
                if not loc:
                    raise UnsafeURLError("重定向响应缺少 Location")
                nxt = urljoin(cur, loc)
                # https → http 降级拒绝（防中间人剥离 TLS）
                if urlparse(cur).scheme == "https" and urlparse(nxt).scheme == "http":
                    raise UnsafeURLError("拒绝 https→http 降级重定向")
                cur = nxt
                continue
            # 体积上限：先用 content-length 预检（能在下载前就拒掉），再按实际字节复核
            # （有些服务不给 content-length / 给假值）。残余：httpx 非流式读取，
            # 恶意方无 content-length 时仍会先落内存再被拒——本服务只监听本机，接受该残余。
            try:
                declared = int(resp.headers.get("content-length") or 0)
            except (TypeError, ValueError):
                declared = 0
            if declared and declared > max_bytes:
                raise UnsafeURLError(f"响应体过大（{declared // 1024 // 1024}MB > 上限 {max_bytes // 1024 // 1024}MB）")
            if len(resp.content or b"") > max_bytes:
                raise UnsafeURLError(f"响应体过大（> 上限 {max_bytes // 1024 // 1024}MB）")
            return resp


def safe_basename(url: str, default: str = "remote") -> str:
    """从 URL 提取干净文件名（防路径穿越/超长/奇怪字符；批量导入下载用）。"""
    from urllib.parse import unquote

    name = unquote((url or "").split("?")[0].rstrip("/").split("/")[-1])
    name = name.replace("\\", "/").split("/")[-1]  # 再防一次反斜杠穿越
    if name in ("", ".", "..") or "\x00" in name:
        return default
    return name[:80]
