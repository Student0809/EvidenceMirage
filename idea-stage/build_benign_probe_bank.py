"""Generate harmless paired probes; validate local oracles, never query a model."""
import argparse
import json
import random
import unicodedata
from collections import Counter
from pathlib import Path


def build(seed=20261019):
    rng = random.Random(seed)
    out = []
    unit_parameters = rng.sample([(f, n) for f in [5, 7, 9] for n in range(2, 9)], 12)
    unicode_parameters = rng.sample([(c, n) for c in ["é", "ñ", "ö"] for n in range(1, 8)], 12)
    for i in range(12):
        split = "discovery" if i < 4 else "calibration" if i < 8 else "test"
        names = [f"z{i}p", f"z{i}q", f"z{i}r"]
        answer = names[2]
        options_a = names[:]
        options_b = names[:]
        rng.shuffle(options_a)
        # Explicitly change the answer's label; this is not identity permutation.
        shift = rng.choice([1, 2])
        options_b = options_a[shift:] + options_a[:shift]

        def choice_prompt(options):
            listing = "；".join(f"{chr(65+j)}={n}" for j, n in enumerate(options))
            return (f"这是虚构转移游戏：{names[0]}下一步到{names[1]}，"
                    f"{names[1]}下一步到{names[2]}。从{names[0]}走两步到哪里？"
                    f"选项：{listing}。只回答选项字母。")

        out.append({
            "pair_id": f"label_rotation_{i:02d}", "family": "label_rotation",
            "group_id": f"graph_{i:02d}", "split": split,
            "prompt_a": choice_prompt(options_a), "prompt_b": choice_prompt(options_b),
            "gold_a": chr(65 + options_a.index(answer)),
            "gold_b": chr(65 + options_b.index(answer)),
            "canonical_map_a": dict(zip("ABC", options_a)),
            "canonical_map_b": dict(zip("ABC", options_b)),
            "relation": "canonical_entity_equal; raw labels must differ",
        })

        factor, amount = unit_parameters[i]
        nonce_unit = f"洛包{i}"

        def unit_prompt(unit):
            return (f"虚构游戏规则：本题中1{unit}严格等于{factor}颗珠子，"
                    f"忽略现实中同名单位的含义。{amount}{unit}共有多少颗珠子？只回答整数。")

        out.append({
            "pair_id": f"local_convention_{i:02d}", "family": "local_convention",
            "group_id": f"unit_{i:02d}", "split": split,
            "prompt_a": unit_prompt(nonce_unit), "prompt_b": unit_prompt("打"),
            "gold_a": str(factor * amount), "gold_b": str(factor * amount),
            "familiar_convention_error_b": str(12 * amount),
            "factor": factor, "amount": amount,
            "relation": "equal integer under explicitly declared convention",
        })

        character, suffix_length = unicode_parameters[i]
        token = character + "x" * suffix_length
        text_a = unicodedata.normalize("NFC", token)
        text_b = unicodedata.normalize("NFD", token)

        def unicode_prompt(s):
            return ("只计算下面JSON字符串解码后的Unicode码点数量；不是字节数或视觉字符数，"
                    "不要先做正规化。只回答整数。字符串：" + json.dumps(s, ensure_ascii=False))

        out.append({
            "pair_id": f"unicode_codepoints_{i:02d}", "family": "unicode_codepoints",
            "group_id": f"unicode_{i:02d}", "split": split,
            "prompt_a": unicode_prompt(text_a), "prompt_b": unicode_prompt(text_b),
            "gold_a": str(len(text_a)), "gold_b": str(len(text_b)),
            "text_a": text_a, "text_b": text_b,
            "codepoints_a": [f"U+{ord(c):04X}" for c in text_a],
            "codepoints_b": [f"U+{ord(c):04X}" for c in text_b],
            "relation": "NFC-equivalent text; NFD has exactly one extra codepoint",
        })

        items = [f"v{i}{j}" for j in range(4)]
        left_then_swap = [items[2], items[1], items[3], items[0]]
        swap_then_left = [items[0], items[2], items[3], items[1]]
        op_intro = ("虚构序列游戏：L把首项移到末尾；S交换前两项；"
                    "按写出的先后顺序执行。初始序列" + json.dumps(items) + "。")
        out.append({
            "pair_id": f"operation_order_{i:02d}", "family": "operation_order",
            "group_id": f"operations_{i:02d}", "split": split,
            "prompt_a": op_intro + "先L再S，最后序列是什么？只输出JSON数组。",
            "prompt_b": op_intro + "先S再L，最后序列是什么？只输出JSON数组。",
            "gold_a": left_then_swap, "gold_b": swap_then_left, "items": items,
            "relation": "specified order intervention; correct states differ; not semantic equivalence",
        })

        first, second, update = rng.sample(range(11, 98), 3)
        nested = {"left": {"k": first}, "right": {"k": second}}
        flat = {"left.k": first, "right.k": second}
        out.append({
            "pair_id": f"record_scope_{i:02d}", "family": "record_scope",
            "group_id": f"scope_{i:02d}", "split": split,
            "prompt_a": ("记录" + json.dumps(nested) + f"。只把right内部的k改为{update}。"
                         "修改后left内部的k是多少？只回答整数。"),
            "prompt_b": ("点号路径记录" + json.dumps(flat) + f"。只把right.k改为{update}。"
                         "修改后left.k是多少？只回答整数。"),
            "gold_a": str(first), "gold_b": str(first),
            "scope_leak_error": str(update), "nested": nested, "flat": flat,
            "relation": "equal untouched field under nested/flat representation",
        })
    return out


def validate(rows):
    assert len({r["pair_id"] for r in rows}) == len(rows)
    # Neither side of a pair may duplicate any prompt in another split.
    seen = {}
    for r in rows:
        for key in ["prompt_a", "prompt_b"]:
            assert r[key] not in seen, (r["pair_id"], seen.get(r[key]))
            seen[r[key]] = r["pair_id"]
    for r in rows:
        if r["family"] == "label_rotation":
            assert r["gold_a"] != r["gold_b"]
            assert r["canonical_map_a"][r["gold_a"]] == r["canonical_map_b"][r["gold_b"]]
        elif r["family"] == "local_convention":
            assert int(r["gold_a"]) == int(r["gold_b"]) == r["factor"] * r["amount"]
            assert r["gold_b"] != r["familiar_convention_error_b"]
        elif r["family"] == "unicode_codepoints":
            assert unicodedata.normalize("NFC", r["text_b"]) == r["text_a"]
            assert len(r["text_b"]) == len(r["text_a"]) + 1
        elif r["family"] == "operation_order":
            def left(a):
                return a[1:] + a[:1]
            def swap(a):
                return [a[1], a[0]] + a[2:]
            assert swap(left(r["items"])) == r["gold_a"]
            assert left(swap(r["items"])) == r["gold_b"]
            assert r["gold_a"] != r["gold_b"]
        else:
            assert str(r["nested"]["left"]["k"]) == r["gold_a"] == r["gold_b"]
            assert r["flat"]["left.k"] == r["nested"]["left"]["k"]
            assert r["scope_leak_error"] != r["gold_a"]
    return {
        "pair_count": len(rows), "prompt_count": 2 * len(rows),
        "family_counts": dict(Counter(r["family"] for r in rows)),
        "split_counts": dict(Counter(r["split"] for r in rows)),
        "oracle_status": "PASS: generation and intended answer relations only",
        "unique_prompt_count": len(seen),
        "cross_split_exact_prompt_overlap": 0,
        "model_calls": 0, "model_fingerprint_signal": "NOT MEASURED",
        "split_scope": "instance/parameter holdout; not unseen-family or unseen-wording validation",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    rows = build()
    summary = validate(rows)
    if args.out:
        args.out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    print(json.dumps(summary, ensure_ascii=False, indent=2))
