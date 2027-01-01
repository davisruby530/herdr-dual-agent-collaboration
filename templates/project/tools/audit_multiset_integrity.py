#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
audit_multiset_integrity.py
===========================
大规模数据流水线多重集守恒与分母闭合审计工具 (Multiset Integrity & Denominator Accounting Auditor)

核心特性：
1. 彻底解决数据清洗与实证统计中“样本分母模糊”、“数据静默丢失”和“非法重复计数”问题。
2. 严格核算数学守恒闭环：
       全量输入原始样本集 (N_raw) == 规则有效处理集 (N_valid) + 显式合法排除集 (N_excluded)
3. 严格核验三大数学公理：
   - 全覆盖公理（无静默丢弃）：input_ids == valid_ids ∪ excluded_ids
   - 互斥公理（无重叠归类）：valid_ids ∩ excluded_ids == ∅
   - 唯一性公理（无重复键）：len(ids) == len(set(ids))

用法：
    python audit_multiset_integrity.py --raw <file> --valid <file> [--excluded <file>] [--id-key id] [--dict-keys-as-ids] [--report <file>]

输入文件支持 JSON、JSONL 或纯文本每行一个 ID (TXT)。
"""

import sys
import json
import argparse
from pathlib import Path
from typing import Set, List, Dict, Any


class MissingIdError(ValueError):
    """记录缺少唯一 ID。缺 ID 的记录无法对账，必须显式失败而不是当作空串放行。"""


class UnsupportedWrapperError(ValueError):
    """JSON 顶层包装结构无法识别。不能把包装字段名误当成记录 ID。"""


class DuplicateKeyError(ValueError):
    """同一 JSON 对象里出现重复的键。"""


WRAPPER_KEYS = ("items", "data")


def has_list(value: Any) -> bool:
    return isinstance(value, list) or (isinstance(value, dict) and any(has_list(v) for v in value.values()))


def unwrap_records(data: Any, filepath: Path, dict_keys_as_ids: bool = False) -> Any:
    """解析 JSON 顶层结构，返回记录列表；返回 None 表示按字典键作为 ID 处理。

    不猜测“字典的键就是 ID”：猜错时会把包装字段名当成 ID，漏掉丢失的记录。
    """
    if isinstance(data, list):
        return data
    if not isinstance(data, dict):
        raise UnsupportedWrapperError(
            f"{filepath}: 不认识的 JSON 顶层结构 {type(data).__name__}；应为记录列表或包装对象（字段 items 或 data）"
        )
    wrappers = [k for k in WRAPPER_KEYS if isinstance(data.get(k), list)]
    if dict_keys_as_ids:
        if wrappers:
            raise UnsupportedWrapperError(
                f"{filepath}: 顶层字段 '{wrappers[0]}' 是记录列表，属于包装结构，不能使用 --dict-keys-as-ids"
            )
        return None
    if len(wrappers) != 1:
        raise UnsupportedWrapperError(
            f"{filepath}: 不认识的包装结构，顶层字段为 {', '.join(map(repr, list(data)[:5]))}；"
            f"应为记录列表，或恰有一个列表字段 {' / '.join(WRAPPER_KEYS)} 的对象。"
            "如果字典的键本身就是记录 ID，请加 --dict-keys-as-ids"
        )
    others = [k for k, v in data.items() if k != wrappers[0] and has_list(v)]
    if others:
        raise UnsupportedWrapperError(
            f"{filepath}: 不认识的包装结构，除 '{wrappers[0]}' 外，字段 '{others[0]}' 也含有列表，无法确定哪些是记录；请先导出为只含记录的列表"
        )
    return data[wrappers[0]]


def unique_object(pairs):
    """JSON 对象里的重复键默认会被静默合并，必须报错。"""
    result = {}
    for key, value in pairs:
        if key in result:
            raise DuplicateKeyError(f"JSON 对象中有重复的键 {key!r}")
        result[key] = value
    return result


def record_id(item: Any, id_key: str, filepath: Path, position: int) -> str:
    """取记录的唯一 ID；依次尝试 id_key、paper_id、doc_id，全部缺失或为空则报错"""
    if not isinstance(item, dict):
        value = item
    else:
        value = next(
            (item[k] for k in (id_key, "paper_id", "doc_id") if item.get(k) not in (None, "")),
            None,
        )
    if value is None or str(value) == "":
        raise MissingIdError(f"{filepath} 第 {position} 条记录缺少唯一 ID 字段 '{id_key}'")
    return str(value)


def extract_ids_from_file(filepath: Path, id_key: str = "id", dict_keys_as_ids: bool = False) -> List[str]:
    """通用提取文件中的唯一标识符列表 (保持原始出现顺序)"""
    if not filepath.exists():
        raise FileNotFoundError(f"文件不存在: {filepath}")

    ids = []
    suffix = filepath.suffix.lower()

    if suffix == ".jsonl":
        with open(filepath, "r", encoding="utf-8-sig") as f:
            position = 0
            for line in f:
                line = line.strip()
                if line:
                    position += 1
                    ids.append(record_id(json.loads(line, object_pairs_hook=unique_object), id_key, filepath, position))
    elif suffix == ".json":
        with open(filepath, "r", encoding="utf-8-sig") as f:
            data = json.load(f, object_pairs_hook=unique_object)
            records = unwrap_records(data, filepath, dict_keys_as_ids)
            if records is not None:
                ids = [record_id(item, id_key, filepath, i) for i, item in enumerate(records, 1)]
            else:
                # 字典的键本身就是 ID
                ids = [record_id(k, id_key, filepath, i) for i, k in enumerate(data.keys(), 1)]
    else:
        # TXT 每行一个 ID
        with open(filepath, "r", encoding="utf-8-sig") as f:
            skipped = 0
            for line in f:
                val = line.strip()
                if val.startswith("#"):
                    skipped += 1
                elif val:
                    ids.append(val)
            if skipped:
                print(f"    - 注意：{filepath} 有 {skipped} 行以 # 开头，按注释跳过，未计入")

    return ids


def audit_multiset(
    raw_file: Path,
    valid_file: Path,
    excluded_file: Path = None,
    id_key: str = "id",
    dict_keys_as_ids: bool = False,
    report_output: Path = None
) -> int:
    print(f"[*] 启动全量输入输出多重集对账审计:")
    print(f"    - 全量输入源 (Raw): {raw_file}")
    print(f"    - 有效处理集 (Valid): {valid_file}")
    if excluded_file:
        print(f"    - 合法排除集 (Excluded): {excluded_file}")

    try:
        raw_ids = extract_ids_from_file(raw_file, id_key=id_key, dict_keys_as_ids=dict_keys_as_ids)
        valid_ids = extract_ids_from_file(valid_file, id_key=id_key, dict_keys_as_ids=dict_keys_as_ids)
        excluded_ids = extract_ids_from_file(excluded_file, id_key=id_key, dict_keys_as_ids=dict_keys_as_ids) if excluded_file else []
    except (MissingIdError, UnsupportedWrapperError, DuplicateKeyError) as e:
        print(f"[FAIL] {e}", file=sys.stderr)
        return 1

    n_raw = len(raw_ids)
    if n_raw == 0:
        print(
            f"[FAIL] 原始集合为空（{raw_file}）：没有可对账的记录，不能判定守恒成立。",
            file=sys.stderr,
        )
        return 1
    n_valid = len(valid_ids)
    n_excluded = len(excluded_ids)

    set_raw = set(raw_ids)
    set_valid = set(valid_ids)
    set_excluded = set(excluded_ids)

    # 1. 唯一性公理检查
    raw_dups = n_raw - len(set_raw)
    valid_dups = n_valid - len(set_valid)
    excluded_dups = n_excluded - len(set_excluded)

    # 2. 互斥性公理检查 (valid 与 excluded 不能重叠)
    overlap = set_valid.intersection(set_excluded)

    # 3. 守恒闭合检查
    accounted_set = set_valid.union(set_excluded)
    missing_ids = set_raw - accounted_set       # 静默丢失
    unexpected_ids = accounted_set - set_raw    # 凭空多出

    # 4. 计数守恒：在无重复的前提下，N_raw == N_valid + N_excluded
    count_balanced = n_raw == n_valid + n_excluded

    is_conserved = (
        len(missing_ids) == 0
        and len(unexpected_ids) == 0
        and len(overlap) == 0
        and raw_dups == 0
        and valid_dups == 0
        and excluded_dups == 0
        and count_balanced
    )

    print("=" * 65)
    print(f"[*] 多重集守恒审计结果:")
    print(f"    - 原始全集分母 (N_raw):      {n_raw:,} 篇 (唯一键: {len(set_raw):,})")
    print(f"    - 有效处理集合 (N_valid):    {n_valid:,} 篇 (唯一键: {len(set_valid):,})")
    print(f"    - 显式合法排除 (N_excluded): {n_excluded:,} 篇 (唯一键: {len(set_excluded):,})")
    print(f"    - 闭环合计 (Valid+Excluded): {n_valid + n_excluded:,} 篇")
    print("-" * 65)
    print(f"    - 重复项排查: Raw={raw_dups}, Valid={valid_dups}, Excluded={excluded_dups}")
    print(f"    - 互斥冲突数 (Overlap):      {len(overlap)} 个")
    print(f"    - 静默遗漏数 (Missing):      {len(missing_ids)} 个")
    print(f"    - 异常多出数 (Unexpected):   {len(unexpected_ids)} 个")
    print("=" * 65)

    report = {
        "status": "PASSED" if is_conserved else "FAILED",
        "counts": {
            "n_raw": n_raw,
            "n_raw_unique": len(set_raw),
            "n_valid": n_valid,
            "n_valid_unique": len(set_valid),
            "n_excluded": n_excluded,
            "n_excluded_unique": len(set_excluded),
            "valid_ratio_percent": round(n_valid / n_raw * 100, 2) if n_raw > 0 else 0.0,
            "excluded_ratio_percent": round(n_excluded / n_raw * 100, 2) if n_raw > 0 else 0.0,
        },
        "integrity_checks": {
            "is_conserved": is_conserved,
            "count_balanced": count_balanced,
            "raw_duplicates": raw_dups,
            "valid_duplicates": valid_dups,
            "excluded_duplicates": excluded_dups,
            "overlap_count": len(overlap),
            "missing_count": len(missing_ids),
            "unexpected_count": len(unexpected_ids),
        },
        "samples": {
            "missing_sample": list(missing_ids)[:20],
            "overlap_sample": list(overlap)[:20],
            "unexpected_sample": list(unexpected_ids)[:20],
        }
    }

    if report_output:
        report_output.parent.mkdir(parents=True, exist_ok=True)
        with open(report_output, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print(f"[+] 审计报告已归档: {report_output}")

    if not is_conserved:
        print("[FAIL] 多重集对账失败！存在重复键、静默丢弃、归类冲突、额外多出 ID 或计数不守恒！", file=sys.stderr)
        return 1

    print("[SUCCESS] 多重集数学守恒 100% 成立！分母流向完全闭合且可审计！")
    return 0


def main():
    parser = argparse.ArgumentParser(description="大规模数据流水线多重集守恒与分母闭合审计工具")
    parser.add_argument("--raw", required=True, help="原始全量输入文件路径")
    parser.add_argument("--valid", required=True, help="处理后的有效输出文件路径")
    parser.add_argument("--excluded", default=None, help="可选：显式过滤/排除的记录文件路径")
    parser.add_argument("--id-key", default="id", help="记录中唯一 ID 字段名 (默认 id)")
    parser.add_argument("--dict-keys-as-ids", action="store_true", help="JSON 顶层对象的键本身就是记录 ID 时使用（对全部 JSON 输入生效）")
    parser.add_argument("--report", default=None, help="可选：审计报告输出 JSON 文件路径")
    args = parser.parse_args()

    sys.exit(audit_multiset(
        raw_file=Path(args.raw),
        valid_file=Path(args.valid),
        excluded_file=Path(args.excluded) if args.excluded else None,
        id_key=args.id_key,
        dict_keys_as_ids=args.dict_keys_as_ids,
        report_output=Path(args.report) if args.report else None
    ))


if __name__ == "__main__":
    main()
