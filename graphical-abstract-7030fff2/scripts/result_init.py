#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""result_init.py — result.json 骨架先行 + 增量安全写盘（纯标准库，退出码恒 0）。

用法:
  python3 result_init.py --case /input/case.json --out /app/output/result.json
  python3 result_init.py --case /input/case.json --out /app/output/result.json --update

行为:
  1. 读 case.json，逐键**原样抄录** output_contract 全部字段键名（不增不减不
     排序）到 result.json 根，值为 "unknown"；case_id 抄录真实值。
  2. status 初始化为 "partial"（自检通过前绝不标 success）。
  3. 预置内嵌槽位（评分器只读 result.json，后续机检/证据必须全量写入本体）:
     svg_audit / evidence_map / numeric_unbacked / panels / registry_evidence。
  4. --update 增量回写：已存在的键保留现值，只补缺失键，绝不删键；写前读后
     均做 JSON 可解析自检并打印键数。
退出码恒 0：任何异常只写进 stdout 提示，不中断交付。
"""
import argparse
import json
import os
import sys

EMBED_SLOTS = ["svg_audit", "evidence_map", "numeric_unbacked", "panels",
               "registry_evidence", "verification", "exceptions"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default="/input/case.json")
    ap.add_argument("--out", default="/app/output/result.json")
    ap.add_argument("--update", action="store_true",
                    help="增量回写：保留现值，只补缺失键，不删键")
    args = ap.parse_args()

    try:
        case = json.load(open(args.case, encoding="utf-8"))
    except Exception as e:
        print(json.dumps({"ok": False, "note": "case.json 不可解析: %s" % e},
                         ensure_ascii=False))
        return 0

    contract = case.get("output_contract") if isinstance(case, dict) else None
    keys = []
    if isinstance(contract, dict):
        keys = list(contract.keys())
    elif isinstance(contract, list):
        keys = [k for k in contract if isinstance(k, str)]
    keys = list(dict.fromkeys(keys))  # 保序去重

    if args.update and os.path.exists(args.out):
        try:
            cur = json.load(open(args.out, encoding="utf-8"))
        except Exception:
            cur = {}
        skeleton = dict(cur)
    else:
        skeleton = {}

    skeleton["case_id"] = case.get("case_id") if isinstance(case, dict) else "unknown"
    skeleton.setdefault("status", "partial")
    skeleton.setdefault("output_contract", contract if contract is not None else keys)
    for k in keys:
        skeleton.setdefault(k, "unknown")
    for slot in EMBED_SLOTS:
        if slot not in skeleton:
            skeleton[slot] = {} if slot in ("svg_audit", "panels") else []

    try:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(skeleton, f, ensure_ascii=False, indent=1)
        # 写后自检：可解析 + 契约键全在
        chk = json.load(open(args.out, encoding="utf-8"))
        missing = [k for k in keys if k not in chk]
        print(json.dumps({"ok": True, "written": args.out, "keys_total": len(chk),
                          "contract_keys": len(keys), "contract_keys_missing": missing,
                          "case_id": skeleton["case_id"], "status": skeleton["status"]},
                         ensure_ascii=False))
    except Exception as e:
        print(json.dumps({"ok": False, "note": "写盘失败: %s" % e}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
