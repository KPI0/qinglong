#!/usr/bin/python3
# -*- coding: utf-8 -*-
# @Date: 2026-02-27
# @LastEditTime: 2026-02-27

"""
🚀 机场流量定时查询推送脚本 v1.0
From: https://github.com/KPI0/qinglong
cron: 0 20 * * *
"""
import requests
import json
import os
from datetime import datetime
import sys

try:
    import notify
except ImportError:
    notify = None

# =============================
# 配置从青龙环境变量读取
# =============================
# 必填：订阅配置（JSON数组）
# SUB_CONFIG_JSON
# 示例：
# [
#   {
#     "name": "机场名称1",
#     "subUrl": "https://xxx/sub?token=xxx"
#   },
#   {
#     "name": "机场名称2",
#     "subUrl": "https://xxx/sub?token=xxx"
#   }
# ]
# 选填：
# ONLY_PUSH_WHEN_LOW=true ，启用“低流量才推送模式”
# LOW_PERCENT=20 ，百分比阈值
# LOW_GB=10 ，GB阈值

SUB_CONFIG_JSON = os.getenv("SUB_CONFIG_JSON", "[]")

# 是否只在低流量时推送
ONLY_PUSH_WHEN_LOW = os.getenv("ONLY_PUSH_WHEN_LOW", "false").lower() == "true"

def get_float_env(name, default=None):
    v = os.getenv(name)
    if v is None or v == "":
        return default
    try:
        return float(v)
    except ValueError:
        return default

LOW_PERCENT = get_float_env("LOW_PERCENT", 20.0)
LOW_GB = get_float_env("LOW_GB", None)

def bytes_to_gb(b):
    return round(b / (1024 ** 3), 2)

def parse_subscription_userinfo(header: str):
    """
    解析 subscription-userinfo:
    upload=...; download=...; total=...; expire=...
    允许出现空值或非数字，做容错处理
    """
    data = {}
    parts = header.split(";")
    for p in parts:
        p = p.strip()
        if "=" not in p:
            continue
        k, v = p.split("=", 1)
        k = k.strip()
        v = v.strip()

        # 空值：例如 expire=
        if v == "":
            data[k] = None
            continue

        # 只接受纯数字（一般都是 bytes/epoch seconds）
        if v.isdigit():
            data[k] = int(v)
        else:
            # 有的机场可能带奇怪格式（极少数），先跳过避免崩
            data[k] = None

    return data

def fetch_usage(sub_url):
    headers = {
        "User-Agent": "clash-meta/1.19.0",
        "Accept": "*/*",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache"
    }

    try:
        resp = requests.get(sub_url, headers=headers, timeout=20)
    except requests.RequestException as e:
        return {"ok": False, "error": f"请求异常: {e}"}
    
    if resp.status_code != 200:
        ct = resp.headers.get("content-type", "")
        return {"ok": False, "error": f"HTTP {resp.status_code} ({ct})"}

    info = resp.headers.get("subscription-userinfo") or resp.headers.get("Subscription-Userinfo")

    if not info:
        return {"ok": False, "error": "未找到 subscription-userinfo"}

    data = parse_subscription_userinfo(info)

    upload = data.get("upload") or 0
    download = data.get("download") or 0
    total = data.get("total") or 0
    expire = data.get("expire")

    used = upload + download
    remain = max(total - used, 0)
    percent = (remain / total * 100) if total else 0

    return {
        "ok": True,
        "used": used,
        "total": total,
        "remain": remain,
        "percent": percent,
        "expire": expire
    }

def send_notify(title, content):
    if notify:
        notify.send(title, content)
    else:
        print("\n" + "="*50)
        print(f"📢 {title}")
        print("="*50)
        print(content)
        print("="*50)
        print("\n💡 提示: 如需推送通知功能，请安装 notify 模块")

def main():
    try:
        config = json.loads(SUB_CONFIG_JSON)
    except:
        print("SUB_CONFIG_JSON 格式错误")
        sys.exit(1)

    if not isinstance(config, list):
        print("SUB_CONFIG_JSON 必须是 JSON 数组")
        sys.exit(1)

    messages = []   # 用来收集所有机场的结果
    failed = False

    for item in config:
        if not isinstance(item, dict):
            failed = True
            messages.append("【配置错误】某条配置不是对象(dict)")
            continue
            
        name = item.get("name")
        sub_url = item.get("subUrl")
        if not name or not sub_url:
            failed = True
            messages.append("【配置错误】缺少 name 或 subUrl")
            continue

        print(f"检测 {name}...")

        result = fetch_usage(sub_url)

        if not result["ok"]:
            failed = True
            messages.append(
                f"【{name}】获取失败\n原因：{result['error']}"
            )
            continue

        used_gb = bytes_to_gb(result["used"])
        total_gb = bytes_to_gb(result["total"])
        remain_gb = bytes_to_gb(result["remain"])
        percent = round(result["percent"], 2)

        expire_str = "N/A"
        if result["expire"]:
            expire_str = datetime.fromtimestamp(result["expire"]).strftime("%Y-%m-%d %H:%M")

        if ONLY_PUSH_WHEN_LOW:
            percent_ok = percent > LOW_PERCENT
            gb_ok = (LOW_GB is None) or (remain_gb > LOW_GB)
            if percent_ok and gb_ok:
                continue

        info_text = (
            f"【{name}】\n"
            f"已用: {used_gb} GB\n"
            f"总量: {total_gb} GB\n"
            f"剩余: {remain_gb} GB ({percent}%)\n"
            f"到期: {expire_str}"
        )

        print(info_text)  

        messages.append(info_text)

    # 如果有需要推送的内容才发送
    if messages:
        title = "流量提醒汇总"
        if failed:
            title = "⚠️ 流量提醒（含异常）"

        final_message = "\n\n".join(messages)
        send_notify(title, final_message)
    else:
        print("未达到推送条件")


if __name__ == "__main__":
    main()