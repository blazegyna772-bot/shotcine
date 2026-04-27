#!/usr/bin/env python3
"""
episode.py - shotcine 工程工具
用法：
  python tools/episode.py init         --ep EP01
  python tools/episode.py render       --ep EP01
  python tools/episode.py export       --ep EP01
  python tools/episode.py video-export --ep EP01
  python tools/episode.py validate     --ep EP01
"""

import argparse
import csv
import json
import os
import re
import sys
from pathlib import Path
from typing import Optional

# - paths --------------------------------------------------------------------

REPO_ROOT = Path(__file__).parent.parent
SCHEMA_DIR = REPO_ROOT / "schemas"
TEMPLATE_PATH = Path(__file__).parent / "episode.json.template"

STORYBOARD_DIR: Optional[Path] = None
EP_DIR_OVERRIDE = None


def read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        sys.exit(f"✗ 找不到文件：{path}")
    except json.JSONDecodeError as exc:
        sys.exit(f"✗ JSON 解析失败：{path}\n  {exc}")


def write_json(path: Path, data: dict):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def infer_episode_from_cwd(cwd: Path) -> Optional[str]:
    cfg_path = cwd / "episode.json"
    if cfg_path.exists():
        cfg = read_json(cfg_path)
        episode = str(cfg.get("episode", "")).strip().upper()
        if re.fullmatch(r"EP\d{2,}", episode):
            return episode

    name = cwd.name.upper()
    if re.fullmatch(r"EP\d{2,}", name):
        return name
    return None


def resolve_storyboard_dir(cwd: Path, override: Optional[str]) -> Path:
    if override:
        return Path(override).expanduser().resolve()

    env_dir = os.getenv("SEEDANCE_STORYBOARD_DIR")
    if env_dir:
        return Path(env_dir).expanduser().resolve()

    if infer_episode_from_cwd(cwd):
        return cwd.parent.resolve()

    cwd_storyboard = cwd / "storyboard"
    if cwd_storyboard.exists():
        return cwd_storyboard.resolve()

    # 兜底：使用 cwd 下的 storyboard/，必要时由 init 创建。
    # 不退回到 skill 自身目录，避免把用户产物写到 skill 安装路径下。
    return (cwd / "storyboard").resolve()


def configure_runtime(storyboard_dir: Path, ep_dir_override: Optional[Path]):
    global STORYBOARD_DIR
    global EP_DIR_OVERRIDE
    STORYBOARD_DIR = storyboard_dir
    EP_DIR_OVERRIDE = ep_dir_override.resolve() if ep_dir_override else None


def resolve_episode_context(cwd: Path, ep: Optional[str]) -> tuple[str, Optional[Path]]:
    inferred = infer_episode_from_cwd(cwd)
    if ep:
        normalized = ep.strip().upper()
        if inferred and inferred == normalized:
            return normalized, cwd.resolve()
        return normalized, None

    if inferred:
        return inferred, cwd.resolve()

    sys.exit("✗ 未提供 --ep，且当前目录无法根据 episode.json 或目录名推断集数")


def schema_file(name: str) -> Path:
    return SCHEMA_DIR / name


def ep_dir(ep: str) -> Path:
    if EP_DIR_OVERRIDE and EP_DIR_OVERRIDE.name.upper() == ep:
        return EP_DIR_OVERRIDE
    return STORYBOARD_DIR / ep


def ep_file(ep: str, name: str) -> Path:
    return ep_dir(ep) / name


def build_initial_assets() -> dict:
    return {
        "characters": [],
        "scenes": [],
        "props": [],
        "metadata": {
            "total_characters": 0,
            "total_scenes": 0,
            "total_props": 0,
        },
    }


def build_initial_shots() -> dict:
    return {
        "shots": [],
        "metadata": {
            "total_shots": 0,
            "total_duration": 0,
            "scenes": [],
        },
    }


def build_initial_prompts(ep: str) -> dict:
    return {
        "prompts": [],
        "metadata": {
            "total_prompts": 0,
            "episode": ep,
        },
    }


def format_episode_label(ep: str) -> str:
    match = re.fullmatch(r"EP(\d{2,})", ep)
    if not match:
        return ep
    return f"第{match.group(1)}集"


def format_speech(speech: list) -> str:
    """把 speech 数组转成 storyboard 台词列格式。"""
    parts = []
    for s in speech:
        t = s.get("type", "dialogue")
        speaker = s.get("speaker") or ""
        suffix = s.get("speaker_suffix") or ""
        text = s.get("text", "")
        if t == "os":
            if speaker:
                label = f"{speaker} ({suffix})" if suffix else f"{speaker} (V.O.)"
            else:
                label = "OS"
            parts.append(f'{label}: "{text}"')
        else:
            parts.append(f'{speaker}: "{text}"')
    return "<br>".join(parts)


def clean_nonempty_lines(text: str) -> list[str]:
    return [line.strip() for line in text.strip().splitlines() if line.strip()]


def normalize_image_prompt_for_group(image_prompt: str) -> str:
    lines = clean_nonempty_lines(image_prompt)
    lines = [line for line in lines if not re.match(r"^@(人物|场景|道具)", line)]
    if len(lines) >= 2:
        lines = lines[:-2]
    return "\n".join(lines).strip()


def normalize_video_prompt_for_group(video_prompt: str) -> str:
    lines = clean_nonempty_lines(video_prompt)
    cleaned = []
    for line in lines:
        if line.startswith("### 镜头"):
            continue
        if re.match(r"^@(人物|场景|道具)", line):
            continue
        if line.startswith("【摄影指令】"):
            continue
        cleaned.append(line)
    return "\n".join(cleaned).strip()


def build_group_map(shots: list, groups_data: dict) -> dict:
    """
    按 groups.json 的分组方案分组。
    groups_data 格式：{"groups": [{"group_id": "G01", "shot_ids": ["01", "02"]}, ...]}
    返回 {group_id: [shot_id, ...]} 有序字典。
    """
    groups = {}
    if groups_data and groups_data.get("groups"):
        for g in groups_data["groups"]:
            gid = g.get("group_id", "G00")
            groups[gid] = g.get("shot_ids", [])
    else:
        for s in shots:
            sid = s["shot_id"]
            groups[sid] = [sid]
    return groups


def collect_assets(shot_ids: list, shot_map: dict, asset_name_map: Optional[dict] = None) -> str:
    """收集一组镜头的资产，去重，按人物→场景→道具排序，拼成 @引用首行。"""
    seen = []
    for sid in shot_ids:
        for asset_id in shot_map.get(sid, {}).get("assets", []):
            if asset_id not in seen:
                seen.append(asset_id)

    def sort_key(asset_id: str):
        if asset_id.startswith("人物"):
            return (0, asset_id)
        if asset_id.startswith("场景"):
            return (1, asset_id)
        return (2, asset_id)

    seen.sort(key=sort_key)
    if asset_name_map:
        return "，".join(
            f"@{asset_id}是{asset_name_map[asset_id]}" if asset_id in asset_name_map else f"@{asset_id}"
            for asset_id in seen
        )
    return "，".join(f"@{asset_id}" for asset_id in seen)


def build_wencai(shot: dict, asset_name_map: Optional[dict] = None) -> str:
    """生成文案列内容。"""
    time_of_day = shot.get("time_of_day", "")
    raw_assets = shot.get("assets", [])
    if asset_name_map:
        asset_names = "、".join(asset_name_map.get(asset_id, asset_id) for asset_id in raw_assets)
    else:
        asset_names = "、".join(raw_assets)

    parts = [
        f"[时间]{time_of_day}",
        f"[资产]{asset_names}",
        f"[画面描述]{shot.get('frame_action', '')}",
    ]

    for speech in shot.get("speech", []):
        speech_type = speech.get("type", "dialogue")
        speaker = speech.get("speaker") or ""
        text = speech.get("text", "")
        if speech_type == "os":
            label = f"{speaker}V.O." if speaker else "OS"
            parts.append(f'[OS]{label}:"{text}"')
        else:
            parts.append(f'[台词]{speaker}说:"{text}"')

    return "\n".join(parts)


# - schema validation ---------------------------------------------------------

def matches_type(expected: str, value) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "null":
        return value is None
    return True


def validate_schema_value(schema: dict, value, path: str = "$") -> list[str]:
    errors = []

    schema_type = schema.get("type")
    if schema_type is not None:
        allowed_types = schema_type if isinstance(schema_type, list) else [schema_type]
        if not any(matches_type(type_name, value) for type_name in allowed_types):
            return [f"{path}: 类型错误，期望 {allowed_types}，实际 {type(value).__name__}"]

    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: 值 {value!r} 不在枚举 {schema['enum']} 中")
    if "const" in schema and value != schema["const"]:
        errors.append(f"{path}: 值 {value!r} 不等于常量 {schema['const']!r}")

    if isinstance(value, str):
        min_length = schema.get("minLength")
        if min_length is not None and len(value) < min_length:
            errors.append(f"{path}: 字符串长度 {len(value)} 小于最小值 {min_length}")
        pattern = schema.get("pattern")
        if pattern and not re.match(pattern, value):
            errors.append(f"{path}: 字符串 {value!r} 不匹配模式 {pattern}")

    if isinstance(value, int) and not isinstance(value, bool):
        minimum = schema.get("minimum")
        if minimum is not None and value < minimum:
            errors.append(f"{path}: 数值 {value} 小于最小值 {minimum}")
        maximum = schema.get("maximum")
        if maximum is not None and value > maximum:
            errors.append(f"{path}: 数值 {value} 大于最大值 {maximum}")

    if isinstance(value, list):
        min_items = schema.get("minItems")
        if min_items is not None and len(value) < min_items:
            errors.append(f"{path}: 数组长度 {len(value)} 小于最小值 {min_items}")
        max_items = schema.get("maxItems")
        if max_items is not None and len(value) > max_items:
            errors.append(f"{path}: 数组长度 {len(value)} 大于最大值 {max_items}")

        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for idx, item in enumerate(value):
                errors.extend(validate_schema_value(item_schema, item, f"{path}[{idx}]"))

        contains_schema = schema.get("contains")
        if contains_schema and not any(not validate_schema_value(contains_schema, item, f"{path}[{idx}]") for idx, item in enumerate(value)):
            errors.append(f"{path}: 数组未包含满足 contains 约束的条目")

    if isinstance(value, dict):
        required = schema.get("required", [])
        for key in required:
            if key not in value:
                errors.append(f"{path}: 缺少必填字段 {key}")

        properties = schema.get("properties", {})
        for key, prop_schema in properties.items():
            if key in value:
                errors.extend(validate_schema_value(prop_schema, value[key], f"{path}.{key}"))

        if schema.get("additionalProperties") is False:
            extra_keys = sorted(set(value.keys()) - set(properties.keys()))
            for key in extra_keys:
                errors.append(f"{path}: 不允许额外字段 {key}")

    for sub_schema in schema.get("allOf", []):
        if "if" in sub_schema and "then" in sub_schema:
            if not validate_schema_value(sub_schema["if"], value, path):
                errors.extend(validate_schema_value(sub_schema["then"], value, path))
        else:
            errors.extend(validate_schema_value(sub_schema, value, path))

    return errors


def validate_against_schema(schema_name: str, data: dict, label: str) -> list[str]:
    schema = read_json(schema_file(schema_name))
    return validate_schema_value(schema, data, label)


def build_asset_lookup(assets_data: dict) -> tuple[dict[str, str], set[str]]:
    asset_name_map = {}
    asset_ids = set()
    for category in ["characters", "scenes", "props"]:
        for item in assets_data.get(category, []):
            asset_id = item.get("asset_id", "")
            name = item.get("name", "")
            if asset_id:
                asset_ids.add(asset_id)
                if name:
                    asset_name_map[asset_id] = name
    return asset_name_map, asset_ids


def build_scene_stats(shots: list) -> list[dict]:
    ordered = []
    scene_index = {}
    for shot in shots:
        scene_id = shot.get("scene_id")
        if scene_id not in scene_index:
            scene_index[scene_id] = len(ordered)
            ordered.append({"scene_id": scene_id, "shot_count": 0, "duration": 0})
        scene = ordered[scene_index[scene_id]]
        scene["shot_count"] += 1
        scene["duration"] += shot.get("duration", 0)
    return ordered


def validate_prompt_block(prompt: dict, shot: dict) -> list[str]:
    errors = []
    shot_id = shot.get("shot_id", "?")
    start_sec = shot.get("time_range", {}).get("start_sec", "")
    end_sec = shot.get("time_range", {}).get("end_sec", "")
    expected_heading = f"### 镜头{shot_id}（{start_sec}-{end_sec}s）"

    image_prompt = prompt.get("image_prompt", "")
    image_lines = clean_nonempty_lines(image_prompt)
    if image_lines:
        if not image_lines[0].startswith("@"):
            errors.append(f"  shot {shot_id}: image_prompt 首行必须是资产引用")
        if any("【" in line or "】" in line for line in image_lines):
            errors.append(f"  shot {shot_id}: image_prompt 不应使用 【字段】 格式")

    video_prompt = prompt.get("video_prompt", "")
    video_lines = clean_nonempty_lines(video_prompt)
    if not video_lines:
        errors.append(f"  shot {shot_id}: video_prompt 为空")
        return errors

    if video_lines[0] != expected_heading:
        errors.append(f"  shot {shot_id}: video_prompt 标题应为 {expected_heading}")

    video_text = "\n".join(video_lines[1:])
    required_fields = ["【景别】", "【空间关系】", "【画面动作】", "【光影影调】"]
    for field_name in required_fields:
        if field_name not in video_text:
            errors.append(f"  shot {shot_id}: video_prompt 缺少 {field_name}")

    if shot.get("speech") and "【台词】" not in video_text:
        errors.append(f"  shot {shot_id}: 有台词镜头缺少 【台词】")
    if "【OS】" in video_text:
        errors.append(f"  shot {shot_id}: 不应单独使用 【OS】 字段")

    photo_lines = [line for line in video_lines if line.startswith("【摄影指令】")]
    for line in photo_lines:
        if line != "【摄影指令】禁BGM,禁字幕。":
            errors.append(f"  shot {shot_id}: 【摄影指令】 写法应固定为 禁BGM,禁字幕。")

    return errors


# - commands -----------------------------------------------------------------

def cmd_init(ep: str):
    target_dir = ep_dir(ep)
    target_dir.mkdir(parents=True, exist_ok=True)

    cfg = target_dir / "episode.json"
    if cfg.exists():
        print(f"⚠️  episode.json 已存在，跳过覆盖：{cfg}")
    else:
        template = read_json(TEMPLATE_PATH)
        template["episode"] = ep
        write_json(cfg, template)
        print(f"✓ 已创建 episode.json：{cfg}")

    initial_files = {
        "assets.json": build_initial_assets(),
        "shots.json": build_initial_shots(),
        "prompts.json": build_initial_prompts(ep),
    }
    for name, data in initial_files.items():
        path = target_dir / name
        if not path.exists():
            write_json(path, data)
            print(f"✓ 已创建初始文件：{path}")
        else:
            print(f"  已存在，跳过：{path}")

    print(f"\n✓ {ep} 目录初始化完成：{target_dir}")


def cmd_render(ep: str):
    shots_path = ep_file(ep, "shots.json")
    data = read_json(shots_path)
    shots = data.get("shots", [])
    if not shots:
        sys.exit("✗ shots.json 中没有镜头数据")

    cfg_path = ep_file(ep, "episode.json")
    title = ""
    if cfg_path.exists():
        cfg = read_json(cfg_path)
        title = cfg.get("title", "")

    heading = f"# 分镜表：{format_episode_label(ep)}"
    if title:
        heading += f"《{title}》"

    lines = [
        heading,
        "",
        "| 编号 | 时段 | 类型 | 景别 | 运镜 | 画面内容 | 台词 |",
        "|---|---|---|---|---|---|---|",
    ]

    for shot in shots:
        shot_id = shot.get("shot_id", "")
        time_range = shot.get("time_range", {})
        start_sec = time_range.get("start_sec", "")
        end_sec = time_range.get("end_sec", "")
        time_str = f"{start_sec}-{end_sec}s"
        shot_type = shot.get("shot_type", "")
        shot_size = shot.get("shot_size", "")
        camera_move = shot.get("camera_move", "")
        frame = shot.get("frame_action", "").replace("|", "｜").replace("\n", "<br>")
        speech_str = format_speech(shot.get("speech", []))
        lines.append(f"| {shot_id} | {time_str} | {shot_type} | {shot_size} | {camera_move} | {frame} | {speech_str} |")

    metadata = data.get("metadata", {})
    total_shots = metadata.get("total_shots", len(shots))
    total_duration = metadata.get("total_duration")
    if total_duration is None:
        total_duration = max((shot.get("time_range", {}).get("end_sec", 0) for shot in shots), default=0)
    lines += [
        "",
        f"**总镜头数：{total_shots}　总时长：{total_duration}秒**",
    ]

    out_path = ep_file(ep, "storyboard.md")
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"✓ storyboard.md 已生成：{out_path}")


def cmd_export(ep: str):
    shots_data = read_json(ep_file(ep, "shots.json"))
    prompts_data = read_json(ep_file(ep, "prompts.json"))
    groups_path = ep_file(ep, "groups.json")

    if not groups_path.exists():
        sys.exit("✗ 未找到 groups.json，请先生成分组方案再执行 export")

    groups_data = read_json(groups_path)
    print(f"✓ 读取分组方案：{groups_path}")

    shots = shots_data.get("shots", [])
    prompts = prompts_data.get("prompts", [])
    shot_map = {shot["shot_id"]: shot for shot in shots}
    prompt_map = {prompt["shot_id"]: prompt for prompt in prompts}
    groups = build_group_map(shots, groups_data)

    asset_name_map = {}
    assets_path = ep_file(ep, "assets.json")
    if assets_path.exists():
        assets_data = read_json(assets_path)
        asset_name_map, _ = build_asset_lookup(assets_data)

    out_path = ep_file(ep, f"{ep}_grouped_prompts.csv")
    with open(out_path, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(["序号", "图片提示词", "视频提示词", "首帧提示词", "尾帧提示词", "文案"])

        idx = 1
        for _, shot_ids in groups.items():
            start_secs = [
                shot_map[sid]["time_range"]["start_sec"]
                for sid in shot_ids
                if sid in shot_map and "time_range" in shot_map[sid]
            ]
            end_secs = [
                shot_map[sid]["time_range"]["end_sec"]
                for sid in shot_ids
                if sid in shot_map and "time_range" in shot_map[sid]
            ]
            group_start = min(start_secs) if start_secs else 0
            group_end = max(end_secs) if end_secs else 0

            asset_ref = collect_assets(shot_ids, shot_map, asset_name_map)
            image_parts = [asset_ref] if asset_ref else []
            for sid in shot_ids:
                prompt = prompt_map.get(sid, {})
                image_prompt = normalize_image_prompt_for_group(prompt.get("image_prompt", ""))
                if image_prompt:
                    image_parts.append(f"shot{sid}\n{image_prompt}")
            image_col = "\n\n".join(image_parts)

            video_parts = [f"第{idx:02d}组（{group_start}-{group_end}s）"]
            for sid in shot_ids:
                prompt = prompt_map.get(sid, {})
                video_prompt = normalize_video_prompt_for_group(prompt.get("video_prompt", ""))
                if video_prompt:
                    video_parts.append(f"shot{sid}\n{video_prompt}")
            video_col = "\n\n".join(video_parts)

            wencai_parts = [build_wencai(shot_map.get(sid, {}), asset_name_map) for sid in shot_ids]
            wencai_col = "\n\n".join(part for part in wencai_parts if part)

            writer.writerow([idx, image_col, video_col, "", "", wencai_col])
            idx += 1

    print(f"✓ grouped_prompts.csv 已生成：{out_path}（共 {len(groups)} 组）")


def cmd_video_export(ep: str):
    prompts_data = read_json(ep_file(ep, "prompts.json"))
    prompts = prompts_data.get("prompts", [])
    prompt_map = {prompt["shot_id"]: prompt for prompt in prompts}

    ordered_shot_ids = list(prompt_map.keys())
    shots_path = ep_file(ep, "shots.json")
    if shots_path.exists():
        shots_data = read_json(shots_path)
        shot_ids_from_shots = [shot.get("shot_id", "") for shot in shots_data.get("shots", [])]
        ordered_shot_ids = [shot_id for shot_id in shot_ids_from_shots if shot_id in prompt_map]
        tail_ids = [shot_id for shot_id in prompt_map.keys() if shot_id not in ordered_shot_ids]
        ordered_shot_ids.extend(tail_ids)

    ordered_prompts = [prompt_map[shot_id]["video_prompt"].strip() for shot_id in ordered_shot_ids if prompt_map.get(shot_id)]
    out_path = ep_file(ep, "video_prompts.txt")
    out_path.write_text("\n\n".join(ordered_prompts) + "\n", encoding="utf-8")
    print(f"✓ video_prompts.txt 已生成：{out_path}")


def cmd_validate(ep: str):
    assets_path = ep_file(ep, "assets.json")
    shots_path = ep_file(ep, "shots.json")
    prompts_path = ep_file(ep, "prompts.json")
    groups_path = ep_file(ep, "groups.json")

    errors = []
    warnings = []
    passed = []

    assets_data = None
    asset_name_map = {}
    asset_ids = set()
    if assets_path.exists():
        assets_data = read_json(assets_path)
        schema_errors = validate_against_schema("assets.schema.json", assets_data, "assets.json")
        if schema_errors:
            errors.append("✗ assets.schema：\n" + "\n".join(f"  {item}" for item in schema_errors))
        else:
            passed.append("✓ assets.schema：通过")
        asset_name_map, asset_ids = build_asset_lookup(assets_data)
    else:
        warnings.append("⚠️  assets.json 不存在，跳过资产 schema 与引用一致性校验")

    shots_data = read_json(shots_path)
    shots = shots_data.get("shots", [])
    shot_schema_errors = validate_against_schema("shots.schema.json", shots_data, "shots.json")
    if shot_schema_errors:
        errors.append("✗ shots.schema：\n" + "\n".join(f"  {item}" for item in shot_schema_errors))
    else:
        passed.append("✓ shots.schema：通过")

    shot_ids = [shot.get("shot_id", "") for shot in shots]
    shot_map = {shot.get("shot_id", ""): shot for shot in shots}

    duration_errors = []
    for shot in shots:
        shot_id = shot.get("shot_id", "?")
        time_range = shot.get("time_range", {})
        start_sec = time_range.get("start_sec")
        end_sec = time_range.get("end_sec")
        duration = shot.get("duration")
        if start_sec is not None and end_sec is not None and duration is not None:
            expected = end_sec - start_sec
            if duration != expected:
                duration_errors.append(f"  shot {shot_id}: duration={duration}，但 end-start={expected}")
    if duration_errors:
        errors.append("✗ 时长一致性：\n" + "\n".join(duration_errors))
    else:
        passed.append(f"✓ 时长一致性：{len(shots)} 镜全部通过")

    timeline_errors = []
    for idx in range(1, len(shots)):
        prev = shots[idx - 1]
        curr = shots[idx]
        prev_end = prev.get("time_range", {}).get("end_sec")
        curr_start = curr.get("time_range", {}).get("start_sec")
        if prev_end is not None and curr_start is not None and prev_end != curr_start:
            timeline_errors.append(
                f"  shot {prev.get('shot_id')} end={prev_end} → shot {curr.get('shot_id')} start={curr_start}（断裂）"
            )
    if timeline_errors:
        errors.append("✗ 时间轴连续：\n" + "\n".join(timeline_errors))
    else:
        passed.append("✓ 时间轴连续：无断裂")

    expected_ids = [str(idx).zfill(2) for idx in range(1, len(shots) + 1)]
    if shot_ids != expected_ids:
        errors.append(f"✗ shot_id 连续：期望 {expected_ids[:5]}...，实际 {shot_ids[:5]}...")
    else:
        passed.append(f"✓ shot_id 连续：{'01 ~ ' + shot_ids[-1] if shot_ids else '空集'}")

    scene_asset_errors = []
    for shot in shots:
        shot_id = shot.get("shot_id", "?")
        assets = shot.get("assets", [])
        has_scene = any(re.match(r"^场景\d+$", asset_id) for asset_id in assets)
        if not has_scene:
            scene_asset_errors.append(f"  shot {shot_id}: assets={assets}，缺少场景资产")
    if scene_asset_errors:
        errors.append("✗ assets 场景资产：\n" + "\n".join(scene_asset_errors))
    else:
        passed.append(f"✓ assets 场景资产：{len(shots)} 镜全部包含")

    if asset_ids:
        asset_ref_errors = []
        for shot in shots:
            shot_id = shot.get("shot_id", "?")
            for asset_id in shot.get("assets", []):
                if asset_id not in asset_ids:
                    asset_ref_errors.append(f"  shot {shot_id}: 引用了不存在的资产 {asset_id}")
        if asset_ref_errors:
            errors.append("✗ 资产引用存在性：\n" + "\n".join(asset_ref_errors))
        else:
            passed.append("✓ 资产引用存在性：shots.json 中引用的资产均存在")

    speaker_errors = []
    for shot in shots:
        shot_id = shot.get("shot_id", "?")
        for speech in shot.get("speech", []):
            if speech.get("type") == "dialogue" and not speech.get("speaker"):
                speaker_errors.append(f"  shot {shot_id}: dialogue 缺少 speaker")
    if speaker_errors:
        errors.append("✗ 台词 speaker：\n" + "\n".join(speaker_errors))
    else:
        passed.append("✓ 台词 speaker：所有 dialogue 均有 speaker")

    metadata = shots_data.get("metadata", {})
    metadata_scene_errors = []
    expected_scenes = build_scene_stats(shots)
    actual_scenes = metadata.get("scenes", [])
    if actual_scenes and actual_scenes != expected_scenes:
        metadata_scene_errors.append(f"  metadata.scenes 应为 {expected_scenes}，实际为 {actual_scenes}")
    if metadata_scene_errors:
        errors.append("✗ metadata.scenes：\n" + "\n".join(metadata_scene_errors))
    else:
        passed.append("✓ metadata.scenes：与 shots 场次统计一致")

    if prompts_path.exists():
        prompts_data = read_json(prompts_path)
        prompts = prompts_data.get("prompts", [])
        prompt_schema_errors = validate_against_schema("prompts.schema.json", prompts_data, "prompts.json")
        if prompt_schema_errors:
            errors.append("✗ prompts.schema：\n" + "\n".join(f"  {item}" for item in prompt_schema_errors))
        else:
            passed.append("✓ prompts.schema：通过")

        prompt_ids = [prompt.get("shot_id", "") for prompt in prompts]
        duplicate_prompt_ids = sorted({shot_id for shot_id in prompt_ids if prompt_ids.count(shot_id) > 1})
        if duplicate_prompt_ids:
            errors.append(f"✗ prompts shot_id 重复：{duplicate_prompt_ids}")
        if prompt_ids != shot_ids:
            errors.append(f"✗ prompts shot_id 对齐：期望 {shot_ids[:5]}...，实际 {prompt_ids[:5]}...")
        else:
            passed.append(f"✓ prompts shot_id 对齐：{len(prompt_ids)} 条完全对应")

        prompt_map = {prompt.get("shot_id", ""): prompt for prompt in prompts}
        prompt_completeness_errors = []
        prompt_structure_errors = []
        for shot_id in shot_ids:
            prompt = prompt_map.get(shot_id)
            if not prompt:
                prompt_completeness_errors.append(f"  shot {shot_id}: 缺少 prompt 条目")
                continue
            if not prompt.get("image_prompt"):
                prompt_completeness_errors.append(f"  shot {shot_id}: 缺少 image_prompt")
            if not prompt.get("video_prompt"):
                prompt_completeness_errors.append(f"  shot {shot_id}: 缺少 video_prompt")
            prompt_structure_errors.extend(validate_prompt_block(prompt, shot_map[shot_id]))

        if prompt_completeness_errors:
            errors.append("✗ prompts 完整性：\n" + "\n".join(prompt_completeness_errors))
        else:
            passed.append("✓ prompts 完整性：所有条目均有 image_prompt 和 video_prompt")

        if prompt_structure_errors:
            errors.append("✗ prompts 结构质量：\n" + "\n".join(prompt_structure_errors))
        else:
            passed.append("✓ prompts 结构质量：标题与字段壳检查通过")
    else:
        warnings.append("⚠️  prompts.json 不存在，跳过 prompts 相关校验")
        prompts = []
        prompt_map = {}

    if groups_path.exists():
        groups_data = read_json(groups_path)
        group_schema_errors = validate_against_schema("groups.schema.json", groups_data, "groups.json")
        if group_schema_errors:
            errors.append("✗ groups.schema：\n" + "\n".join(f"  {item}" for item in group_schema_errors))
        else:
            passed.append("✓ groups.schema：通过")

        groups = build_group_map(shots, groups_data)
        flattened_ids = []
        group_errors = []
        for group_id, group_shot_ids in groups.items():
            if not group_shot_ids:
                group_errors.append(f"  {group_id}: 空组")
                continue
            for shot_id in group_shot_ids:
                if shot_id not in shot_map:
                    group_errors.append(f"  {group_id}: 引用了不存在的 shot_id {shot_id}")
            flattened_ids.extend(group_shot_ids)

            group_total = sum(shot_map[shot_id].get("duration", 0) for shot_id in group_shot_ids if shot_id in shot_map)
            if group_total > 17:
                warnings.append(f"⚠️  {group_id} 组时长 {group_total}s 超过 17s，建议检查分组")

        duplicate_group_shots = sorted({shot_id for shot_id in flattened_ids if flattened_ids.count(shot_id) > 1})
        if duplicate_group_shots:
            group_errors.append(f"  groups.json 存在重复镜头：{duplicate_group_shots}")

        if flattened_ids != shot_ids:
            group_errors.append(f"  groups.json 覆盖/顺序不一致：期望 {shot_ids}，实际 {flattened_ids}")

        if group_errors:
            errors.append("✗ groups 覆盖与顺序：\n" + "\n".join(group_errors))
        else:
            passed.append("✓ groups 覆盖与顺序：完整、无重复、顺序正确")

        if prompts and not prompt_map:
            warnings.append("⚠️  groups.json 已存在，但 prompts 映射不可用，未执行导出前一致性深校验")
    else:
        warnings.append("⚠️  groups.json 不存在，跳过分组相关校验")

    report_lines = [f"=== validate 报告：{ep} ===", ""]
    report_lines.extend(passed)
    if warnings:
        report_lines.append("")
        report_lines.extend(warnings)
    if errors:
        report_lines.append("")
        report_lines.extend(errors)
    report_lines += [
        "",
        f"总计：{len(passed)} 项通过，{len(warnings)} 项警告，{len(errors)} 项失败",
    ]

    report = "\n".join(report_lines)
    print(report)

    report_path = ep_file(ep, "validate_report.txt")
    report_path.write_text(report + "\n", encoding="utf-8")
    print(f"\n报告已写入：{report_path}")

    if errors:
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description="shotcine 工程工具")
    parser.add_argument("command", choices=["init", "render", "export", "video-export", "validate"])
    parser.add_argument("--ep", help="集数前缀，如 EP01；若当前目录可推断则可省略")
    parser.add_argument("--storyboard-dir", help="可选：显式指定集目录根路径")
    args = parser.parse_args()

    cwd = Path.cwd().resolve()
    storyboard_dir = resolve_storyboard_dir(cwd, args.storyboard_dir)
    ep, ep_dir_override = resolve_episode_context(cwd, args.ep)
    configure_runtime(storyboard_dir, ep_dir_override)

    if args.command == "init":
        cmd_init(ep)
    elif args.command == "render":
        cmd_render(ep)
    elif args.command == "export":
        cmd_export(ep)
    elif args.command == "video-export":
        cmd_video_export(ep)
    elif args.command == "validate":
        cmd_validate(ep)


if __name__ == "__main__":
    main()
