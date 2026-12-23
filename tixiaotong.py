#!/usr/bin/env python3
"""题小通开放导入 CLI（零外部依赖，仅使用 Python 3 标准库）。

支持：
  - whoami        校验个人 API 令牌、会员状态、每日配额与支持格式
  - banks         列出自己的题库
  - validate      本地校验 JSON 题库格式与本地图片路径
  - push          将 JSON 题库（含全部题型、公式、本地图片自动上传）推送到题小通（免费）
  - file          直传结构化模板文件（.xlsx / .xlsm / .csv / .json / .md / .txt，免费）
  - upload-image  上传单张题目图片到指定题库并返回安全 URL
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any

DEFAULT_BASE_URL = "https://tixiaotong-backend.ucanrich.com/api/v1"
DEFAULT_CONFIG_PATH = Path.home() / ".config" / "tixiaotong" / "config.json"
MAX_IMAGE_BYTES = 8 * 1024 * 1024
ALLOWED_API_HOSTS = {
    "tixiaotong-backend.ucanrich.com",
    "tixiaotong.com",
    "www.tixiaotong.com",
}
LOOPBACK_API_HOSTS = {"127.0.0.1", "localhost", "::1"}

SUPPORTED_TYPES = {
    "single_choice",
    "multiple_choice",
    "true_false",
    "fill_blank",
    "short_answer",
}

TYPE_ALIASES = {
    "single": "single_choice",
    "singlechoice": "single_choice",
    "单选": "single_choice",
    "单选题": "single_choice",
    "multiple": "multiple_choice",
    "multiplechoice": "multiple_choice",
    "multi": "multiple_choice",
    "多选": "multiple_choice",
    "多选题": "multiple_choice",
    "judge": "true_false",
    "truefalse": "true_false",
    "boolean": "true_false",
    "判断": "true_false",
    "判断题": "true_false",
    "fill": "fill_blank",
    "fillblank": "fill_blank",
    "blank": "fill_blank",
    "填空": "fill_blank",
    "填空题": "fill_blank",
    "short": "short_answer",
    "shortanswer": "short_answer",
    "简答": "short_answer",
    "简答题": "short_answer",
    "问答": "short_answer",
    "问答题": "short_answer",
    "背诵": "short_answer",
    "背诵题": "short_answer",
}

TEMPLATE_FILE_EXTS = {".json", ".xlsx", ".xlsm", ".csv", ".md", ".markdown", ".txt"}
IMAGE_FILE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


class APIError(RuntimeError):
    def __init__(self, status: int, code: str, message: str, raw: Any = None):
        self.status = status
        self.code = code
        self.message = message
        self.raw = raw
        super().__init__(f"[{status} {code}] {message}")


def load_config(config_path: Path = DEFAULT_CONFIG_PATH) -> dict[str, str]:
    if not config_path.exists():
        return {}
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return {str(k): str(v) for k, v in data.items() if v is not None}
    except Exception:
        return {}
    return {}


def validate_base_url(base_url: str) -> str:
    parsed = urllib.parse.urlparse(base_url)
    scheme = (parsed.scheme or "").lower()
    host = (parsed.hostname or "").lower()
    if not host or scheme not in {"http", "https"}:
        raise SystemExit(f"无效的 API 基础地址: {base_url}")
    if host in LOOPBACK_API_HOSTS:
        return base_url
    if host in ALLOWED_API_HOSTS:
        if scheme != "https":
            raise SystemExit("连接题小通官方服务必须使用 https://")
        return base_url
    if os.environ.get("TIXIAOTONG_ALLOW_CUSTOM_BASE_URL") == "1":
        if scheme != "https":
            raise SystemExit("自定义 API 地址必须使用 https://")
        return base_url
    raise SystemExit(
        f"出于安全保护，拒绝将题小通 API 令牌发送到非官方域名（{host}）。\n"
        "如确需指向自建/测试网关，请先手动设置环境变量 TIXIAOTONG_ALLOW_CUSTOM_BASE_URL=1。"
    )


def resolve_credentials(args: argparse.Namespace) -> tuple[str, str]:
    cfg = load_config()
    token = (
        getattr(args, "token", None)
        or os.environ.get("TIXIAOTONG_API_TOKEN")
        or cfg.get("token")
        or ""
    ).strip()
    base_url = (
        getattr(args, "base_url", None)
        or os.environ.get("TIXIAOTONG_API_BASE_URL")
        or cfg.get("baseUrl")
        or DEFAULT_BASE_URL
    ).strip().rstrip("/")
    if not token:
        raise SystemExit(
            "未配置题小通 API 令牌。请先在 https://tixiaotong.com/developers 创建令牌，\n"
            "然后执行：export TIXIAOTONG_API_TOKEN='txt_pat_你的令牌'。"
        )
    return validate_base_url(base_url), token


def encode_multipart(fields: dict[str, str], files: list[tuple[str, str, bytes, str]]) -> tuple[bytes, str]:
    boundary = f"----TixiaotongBoundary{uuid.uuid4().hex}"
    parts: list[bytes] = []
    for name, value in fields.items():
        parts.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
            f"{value}\r\n".encode("utf-8")
        )
    for field_name, filename, data, content_type in files:
        safe_name = filename.replace('"', "_")
        parts.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{field_name}"; filename="{safe_name}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n".encode("utf-8")
        )
        parts.append(data)
        parts.append(b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


class Client:
    def __init__(self, base_url: str, token: str, timeout: int = 120):
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout

    def request_json(
        self,
        method: str,
        path: str,
        *,
        payload: Any = None,
        raw_body: bytes | None = None,
        content_type: str | None = None,
        timeout: int | None = None,
    ) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/json",
            "User-Agent": "tixiaotong-upload-skill/1.0",
        }
        data: bytes | None = raw_body
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
        elif content_type:
            headers["Content-Type"] = content_type

        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout) as resp:
                body = resp.read().decode("utf-8", errors="replace")
                return json.loads(body) if body.strip() else {}
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            code = "http_error"
            message = body.strip() or exc.reason
            parsed: Any = None
            try:
                parsed = json.loads(body)
                if isinstance(parsed, dict) and isinstance(parsed.get("error"), dict):
                    code = str(parsed["error"].get("code") or code)
                    message = str(parsed["error"].get("message") or message)
            except Exception:
                pass
            raise APIError(exc.code, code, message, parsed) from exc
        except urllib.error.URLError as exc:
            raise APIError(0, "network_error", f"网络请求失败: {exc.reason}") from exc

    def upload_multipart(
        self,
        path: str,
        file_path: Path,
        *,
        field_name: str = "file",
        fields: dict[str, str] | None = None,
        timeout: int = 180,
    ) -> dict[str, Any]:
        mime_type, _ = mimetypes.guess_type(file_path.name)
        if not mime_type:
            mime_type = "application/octet-stream"
        body, content_type = encode_multipart(
            fields or {},
            [(field_name, file_path.name, file_path.read_bytes(), mime_type)],
        )
        return self.request_json(
            "POST",
            path,
            raw_body=body,
            content_type=content_type,
            timeout=timeout,
        )


def normalize_type(raw: Any) -> str:
    value = str(raw or "").strip().lower()
    compact = value.replace("_", "").replace("-", "").replace(" ", "")
    if value in SUPPORTED_TYPES:
        return value
    return TYPE_ALIASES.get(compact, TYPE_ALIASES.get(value, value))


def load_questions_file(path: Path) -> tuple[list[dict[str, Any]], str]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, list):
        return raw, path.name
    if isinstance(raw, dict) and isinstance(raw.get("questions"), list):
        return raw["questions"], str(raw.get("fileName") or path.name)
    raise ValueError("JSON 顶层必须是题目数组 [...] 或包含 questions 数组的对象")


def _is_within_root(target: Path, root: Path) -> bool:
    try:
        return os.path.commonpath([str(root.resolve()), str(target.resolve())]) == str(root.resolve())
    except ValueError:
        return False


def resolve_safe_local_image(
    local_ref: str,
    base_dir: Path,
    *,
    allow_external: bool = False,
) -> tuple[Path | None, str | None]:
    ref = str(local_ref or "").strip()
    if not ref:
        return None, "图片路径为空"
    candidate = Path(ref) if os.path.isabs(ref) else (base_dir / ref)
    resolved = candidate.resolve()
    if not allow_external:
        cwd = Path.cwd().resolve()
        if not (_is_within_root(resolved, base_dir) or _is_within_root(resolved, cwd)):
            return None, f"拒绝读取工作目录外的本地图片（防越界泄露隐私；如确认要上传请显式添加 --allow-external-images）: {local_ref}"
    if not resolved.exists() or not resolved.is_file():
        return None, f"本地图片不存在: {local_ref}"
    if resolved.suffix.lower() not in IMAGE_FILE_EXTS:
        return None, f"不支持的图片格式（仅支持 JPG/PNG/WebP/GIF）: {local_ref}"
    if resolved.stat().st_size > MAX_IMAGE_BYTES:
        return None, f"图片超过 8MB 限制: {local_ref}"
    return resolved, None


def _collect_local_image_paths_from_blocks(
    blocks: Any,
    base_dir: Path,
    errors: list[str],
    prefix: str,
    *,
    allow_external: bool = False,
) -> list[Path]:
    paths: list[Path] = []
    if not isinstance(blocks, list):
        return paths
    for idx, block in enumerate(blocks):
        if not isinstance(block, dict):
            continue
        btype = str(block.get("type") or "").lower()
        if btype == "image":
            local_path = str(block.get("localPath") or "").strip()
            if local_path:
                resolved, err = resolve_safe_local_image(local_path, base_dir, allow_external=allow_external)
                if err:
                    errors.append(f"{prefix}[{idx}]: {err}")
                elif resolved is not None:
                    paths.append(resolved)
        for child_key in ("children",):
            children = block.get(child_key)
            if isinstance(children, list):
                for cidx, inline in enumerate(children):
                    if isinstance(inline, dict) and str(inline.get("type") or "").lower() == "image":
                        local_path = str(inline.get("localPath") or "").strip()
                        if local_path:
                            resolved, err = resolve_safe_local_image(local_path, base_dir, allow_external=allow_external)
                            if err:
                                errors.append(f"{prefix}[{idx}].children[{cidx}]: {err}")
                            elif resolved is not None:
                                paths.append(resolved)
    return paths


def validate_questions(
    questions: list[dict[str, Any]],
    base_dir: Path,
    *,
    allow_external_images: bool = False,
) -> tuple[list[str], list[str], int]:
    errors: list[str] = []
    warnings: list[str] = []
    local_images: set[Path] = set()

    if not questions:
        errors.append("题目列表为空")
        return errors, warnings, 0

    for idx, item in enumerate(questions, start=1):
        if not isinstance(item, dict):
            errors.append(f"第 {idx} 题不是合法对象")
            continue
        qtype = normalize_type(item.get("type"))
        if qtype not in SUPPORTED_TYPES:
            errors.append(f"第 {idx} 题 type 无效（{item.get('type')!r}），必须是 {', '.join(sorted(SUPPORTED_TYPES))}")
        stem = str(item.get("stem") or "").strip()
        stem_rich = item.get("stemRich")
        stem_images = item.get("stemImages") or item.get("images")
        if not stem and not stem_rich and not stem_images:
            errors.append(f"第 {idx} 题缺少题干 stem")

        options = item.get("options")
        if qtype in {"single_choice", "multiple_choice"}:
            if not isinstance(options, list) or len(options) < 2:
                errors.append(f"第 {idx} 题（{qtype}）至少需要 2 个选项")
        if isinstance(options, list):
            for oidx, opt in enumerate(options):
                if isinstance(opt, dict):
                    local_images.update(
                        _collect_local_image_paths_from_blocks(
                            opt.get("content"),
                            base_dir,
                            errors,
                            f"第 {idx} 题 options[{oidx}].content",
                            allow_external=allow_external_images,
                        )
                    )
                    for img in opt.get("images") or []:
                        resolved, err = resolve_safe_local_image(str(img), base_dir, allow_external=allow_external_images)
                        if err:
                            errors.append(f"第 {idx} 题 options[{oidx}].images: {err}")
                        elif resolved is not None:
                            local_images.add(resolved)

        answer = item.get("answer")
        blank_answers = item.get("blankAnswers")
        has_answer = (isinstance(answer, list) and any(str(a).strip() for a in answer)) or (
            isinstance(blank_answers, list) and len(blank_answers) > 0
        )
        if not has_answer:
            warnings.append(f"第 {idx} 题没有提供标准答案（允许导入，刷题时将作为无答案题展示）")

        for field in ("stemRich", "materialRich", "explanationRich"):
            local_images.update(
                _collect_local_image_paths_from_blocks(
                    item.get(field),
                    base_dir,
                    errors,
                    f"第 {idx} 题 {field}",
                    allow_external=allow_external_images,
                )
            )
        for field in ("stemImages", "images", "materialImages", "explanationImages"):
            imgs = item.get(field)
            if isinstance(imgs, list):
                for img in imgs:
                    resolved, err = resolve_safe_local_image(str(img), base_dir, allow_external=allow_external_images)
                    if err:
                        errors.append(f"第 {idx} 题 {field}: {err}")
                    elif resolved is not None:
                        local_images.add(resolved)

    return errors, warnings, len(local_images)


def _ensure_rich_with_text(existing: Any, plain_text: str) -> list[dict[str, Any]]:
    if isinstance(existing, list) and len(existing) > 0:
        return copy.deepcopy(existing)
    blocks: list[dict[str, Any]] = []
    if plain_text.strip():
        blocks.append({"type": "text", "text": plain_text.strip()})
    return blocks


def prepare_questions_with_images(
    questions: list[dict[str, Any]],
    base_dir: Path,
    upload_fn,
    *,
    allow_external_images: bool = False,
) -> tuple[list[dict[str, Any]], int]:
    """规范化题目并自动上传所有 localPath / *Images 引用的本地图片（按文件内容 SHA-256 去重）。"""
    uploaded_cache: dict[str, str] = {}
    upload_count = 0

    def resolve_and_upload(local_ref: str) -> str:
        nonlocal upload_count
        resolved, err = resolve_safe_local_image(local_ref, base_dir, allow_external=allow_external_images)
        if err or resolved is None:
            raise ValueError(err or f"本地图片路径无效: {local_ref}")
        digest = hashlib.sha256(resolved.read_bytes()).hexdigest()
        if digest in uploaded_cache:
            return uploaded_cache[digest]
        url = upload_fn(resolved)
        uploaded_cache[digest] = url
        upload_count += 1
        return url

    def rewrite_blocks(blocks: Any) -> Any:
        if not isinstance(blocks, list):
            return blocks
        out = []
        for block in blocks:
            if not isinstance(block, dict):
                out.append(block)
                continue
            item = copy.deepcopy(block)
            if str(item.get("type") or "").lower() == "image" and item.get("localPath"):
                item["url"] = resolve_and_upload(str(item.pop("localPath")))
            if isinstance(item.get("children"), list):
                for child in item["children"]:
                    if isinstance(child, dict) and str(child.get("type") or "").lower() == "image" and child.get("localPath"):
                        child["url"] = resolve_and_upload(str(child.pop("localPath")))
            out.append(item)
        return out

    prepared: list[dict[str, Any]] = []
    for raw in questions:
        q = copy.deepcopy(raw)
        q["type"] = normalize_type(q.get("type"))

        # 处理便捷字段 stemImages / images / materialImages / explanationImages
        for shortcut_key, rich_key, text_key in (
            ("stemImages", "stemRich", "stem"),
            ("images", "stemRich", "stem"),
            ("materialImages", "materialRich", "material"),
            ("explanationImages", "explanationRich", "explanation"),
        ):
            imgs = q.pop(shortcut_key, None)
            if isinstance(imgs, list) and imgs:
                blocks = _ensure_rich_with_text(q.get(rich_key), str(q.get(text_key) or ""))
                for img in imgs:
                    blocks.append({"type": "image", "localPath": str(img)})
                q[rich_key] = blocks

        for rich_key in ("stemRich", "materialRich", "explanationRich"):
            if rich_key in q:
                q[rich_key] = rewrite_blocks(q[rich_key])

        if isinstance(q.get("options"), list):
            for opt in q["options"]:
                if not isinstance(opt, dict):
                    continue
                opt_imgs = opt.pop("images", None)
                if isinstance(opt_imgs, list) and opt_imgs:
                    blocks = _ensure_rich_with_text(opt.get("content"), str(opt.get("text") or ""))
                    for img in opt_imgs:
                        blocks.append({"type": "image", "localPath": str(img)})
                    opt["content"] = blocks
                if "content" in opt:
                    opt["content"] = rewrite_blocks(opt["content"])

        if not str(q.get("stem") or "").strip() and isinstance(q.get("stemRich"), list):
            texts = [str(b.get("text") or "").strip() for b in q["stemRich"] if isinstance(b, dict) and b.get("text")]
            q["stem"] = "\n".join(texts) if texts else "[图片题]"

        prepared.append(q)

    return prepared, upload_count


def ensure_target_bank(
    client: Client,
    *,
    bank_id: int | None,
    title: str | None,
    description: str,
    visibility: str,
) -> tuple[int, str, bool]:
    if bank_id and bank_id > 0:
        detail = client.request_json("GET", f"/open/banks/{bank_id}")
        return bank_id, str(detail.get("webUrl") or f"https://tixiaotong.com/bank/{bank_id}"), False
    if not title or not title.strip():
        raise SystemExit("未指定 --bank-id 时必须提供 --title 题库名称")
    payload: dict[str, Any] = {
        "title": title.strip(),
        "description": description.strip(),
    }
    if visibility:
        payload["visibility"] = visibility
    created = client.request_json("POST", "/open/banks", payload=payload)
    bank = created.get("bank") or {}
    new_id = int(bank["id"])
    return new_id, str(created.get("webUrl") or f"https://tixiaotong.com/bank/{new_id}"), True


def cmd_whoami(args: argparse.Namespace) -> None:
    base_url, token = resolve_credentials(args)
    client = Client(base_url, token)
    data = client.request_json("GET", "/open/me")
    print(json.dumps(data, ensure_ascii=False, indent=2))


def cmd_banks(args: argparse.Namespace) -> None:
    base_url, token = resolve_credentials(args)
    client = Client(base_url, token)
    data = client.request_json("GET", "/open/banks")
    print(json.dumps(data, ensure_ascii=False, indent=2))


def cmd_validate(args: argparse.Namespace) -> None:
    path = Path(args.input).resolve()
    questions, _ = load_questions_file(path)
    errors, warnings, image_count = validate_questions(
        questions, path.parent, allow_external_images=bool(args.allow_external_images)
    )
    result = {
        "valid": len(errors) == 0,
        "questionCount": len(questions),
        "localImageCount": image_count,
        "errors": errors,
        "warnings": warnings,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if errors:
        sys.exit(1)


def cmd_upload_image(args: argparse.Namespace) -> None:
    base_url, token = resolve_credentials(args)
    file_path = Path(args.file).resolve()
    if not file_path.exists():
        raise SystemExit(f"图片文件不存在: {file_path}")
    if file_path.suffix.lower() not in IMAGE_FILE_EXTS:
        raise SystemExit("仅支持 JPG、PNG、WebP、GIF 图片")
    if file_path.stat().st_size > MAX_IMAGE_BYTES:
        raise SystemExit("图片不能超过 8MB")
    client = Client(base_url, token)
    data = client.upload_multipart(f"/open/banks/{args.bank_id}/images", file_path)
    print(json.dumps(data, ensure_ascii=False, indent=2))


def cmd_push(args: argparse.Namespace) -> None:
    path = Path(args.input).resolve()
    questions, file_name = load_questions_file(path)
    allow_external = bool(args.allow_external_images)
    errors, warnings, _ = validate_questions(questions, path.parent, allow_external_images=allow_external)
    if errors:
        print(json.dumps({"valid": False, "errors": errors, "warnings": warnings}, ensure_ascii=False, indent=2), file=sys.stderr)
        sys.exit(1)

    base_url, token = resolve_credentials(args)
    client = Client(base_url, token)
    bank_id, web_url, created_new = ensure_target_bank(
        client,
        bank_id=args.bank_id,
        title=args.title or path.stem,
        description=args.description or "",
        visibility=args.visibility or "",
    )

    def upload_image(img_path: Path) -> str:
        resp = client.upload_multipart(f"/open/banks/{bank_id}/images", img_path)
        url = str(resp.get("url") or "").strip()
        if not url:
            raise RuntimeError(f"上传图片未返回 URL: {img_path}")
        return url

    prepared, uploaded_images = prepare_questions_with_images(
        questions, path.parent, upload_image, allow_external_images=allow_external
    )

    batch_size = max(1, min(int(args.batch_size or 500), 3000))
    total_imported = 0
    total_skipped = 0
    import_errors: list[str] = []

    for start in range(0, len(prepared), batch_size):
        chunk = prepared[start : start + batch_size]
        resp = client.request_json(
            "POST",
            f"/open/banks/{bank_id}/import",
            payload={"fileName": file_name, "questions": chunk},
        )
        res = resp.get("result") or {}
        total_imported += int(res.get("imported") or 0)
        total_skipped += int(res.get("skipped") or 0)
        import_errors.extend(res.get("errors") or [])

    summary = {
        "ok": True,
        "bankId": bank_id,
        "createdNewBank": created_new,
        "webUrl": web_url,
        "imported": total_imported,
        "skipped": total_skipped,
        "uploadedImages": uploaded_images,
        "warnings": warnings,
        "errors": import_errors,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def cmd_file(args: argparse.Namespace) -> None:
    file_path = Path(args.file).resolve()
    if not file_path.exists():
        raise SystemExit(f"文件不存在: {file_path}")
    if file_path.suffix.lower() not in TEMPLATE_FILE_EXTS and not args.format:
        raise SystemExit(
            f"结构化文件直传仅支持 {', '.join(sorted(TEMPLATE_FILE_EXTS))}；"
            f"PDF/Word/PPT 等原始资料请由当前 AI 先整理为 questions.json 后使用 push 命令推送。"
        )
    base_url, token = resolve_credentials(args)
    client = Client(base_url, token)
    bank_id, web_url, created_new = ensure_target_bank(
        client,
        bank_id=args.bank_id,
        title=args.title or file_path.stem,
        description=args.description or "",
        visibility=args.visibility or "",
    )
    fields = {}
    if args.format:
        fields["format"] = args.format
    resp = client.upload_multipart(f"/open/banks/{bank_id}/import", file_path, fields=fields)
    resp["createdNewBank"] = created_new
    resp.setdefault("webUrl", web_url)
    print(json.dumps(resp, ensure_ascii=False, indent=2))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tixiaotong.py", description="题小通开放导入 CLI")
    parser.add_argument("--token", help="题小通个人 API 令牌（默认读取环境变量 TIXIAOTONG_API_TOKEN）")
    parser.add_argument("--base-url", help=f"API 基础地址（默认 {DEFAULT_BASE_URL}）")

    sub = parser.add_subparsers(dest="command", required=True)

    p_who = sub.add_parser("whoami", help="校验令牌与查看账号额度/支持格式")
    p_who.set_defaults(func=cmd_whoami)

    p_banks = sub.add_parser("banks", help="列出我的题库")
    p_banks.set_defaults(func=cmd_banks)

    p_val = sub.add_parser("validate", help="本地校验 JSON 题库结构与本地图片路径")
    p_val.add_argument("input", help="JSON 题库文件路径")
    p_val.add_argument("--allow-external-images", action="store_true", help="显式允许引用工作目录外的本地图片")
    p_val.set_defaults(func=cmd_validate)

    p_img = sub.add_parser("upload-image", help="上传单张题目图片并返回题小通安全 URL")
    p_img.add_argument("--bank-id", type=int, required=True, help="目标题库 ID")
    p_img.add_argument("--file", required=True, help="图片文件路径（JPG/PNG/WebP/GIF）")
    p_img.set_defaults(func=cmd_upload_image)

    p_push = sub.add_parser("push", help="将结构化 JSON 题库（支持本地图片自动上传）推送到题小通（免费）")
    p_push.add_argument("--input", required=True, help="JSON 题库文件路径")
    p_push.add_argument("--title", help="新建题库名称（不传 --bank-id 时使用，缺省取文件名）")
    p_push.add_argument("--description", default="", help="新建题库简介")
    p_push.add_argument("--bank-id", type=int, help="追加到已有题库 ID")
    p_push.add_argument("--visibility", choices=["public", "private"], default="", help="兼容保留参数（新建题库一律默认私有，仅自己可见）")
    p_push.add_argument("--batch-size", type=int, default=500, help="每批推送题数（1..3000，默认 500）")
    p_push.add_argument("--allow-external-images", action="store_true", help="显式允许读取工作目录外的本地图片")
    p_push.set_defaults(func=cmd_push)

    p_file = sub.add_parser("file", help="直传结构化模板文件（.xlsx/.xlsm/.csv/.json/.md/.txt，免费）")
    p_file.add_argument("--file", required=True, help="结构化题库文件路径")
    p_file.add_argument("--title", help="新建题库名称")
    p_file.add_argument("--description", default="", help="新建题库简介")
    p_file.add_argument("--bank-id", type=int, help="追加到已有题库 ID")
    p_file.add_argument("--visibility", choices=["public", "private"], default="", help="兼容保留参数（新建题库一律默认私有，仅自己可见）")
    p_file.add_argument("--format", default="", help="显式指定格式（xlsx/csv/json/markdown/text）")
    p_file.set_defaults(func=cmd_file)

    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        args.func(args)
    except APIError as exc:
        print(
            json.dumps(
                {"ok": False, "status": exc.status, "code": exc.code, "message": exc.message},
                ensure_ascii=False,
                indent=2,
            ),
            file=sys.stderr,
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
