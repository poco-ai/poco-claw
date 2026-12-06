#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""
MiniMax Text-to-Image — synchronous generation with optional character reference.

Usage:
  python3 minimax_image.py "A cat in space" -o cat.png
  python3 minimax_image.py "Mountain landscape" -o bg.png --ratio 16:9
  python3 minimax_image.py "Funko Pop figurine waving" -o sticker.png --subject-ref photo.jpg

Env: MINIMAX_API_KEY (required)
"""

import os
import sys
import base64
import argparse
from pathlib import Path
import requests

API_KEY = os.getenv("MINIMAX_API_KEY")
# China Mainland: https://api.minimaxi.com/v1
# Overseas:       https://api.minimax.io/v1
API_BASE = os.getenv("MINIMAX_API_BASE")
if not API_BASE:
    raise SystemExit("ERROR: MINIMAX_API_BASE is not set.")

H3_MODELS = {"MiniMax-H3-Image", "MiniMax-H3-Image-Highspeed"}
ASPECT_RATIOS = ["1:1", "16:9", "4:3", "3:2", "2:3", "3:4", "9:16", "21:9"]


def _headers():
    if not API_KEY:
        raise SystemExit("ERROR: MINIMAX_API_KEY is not set.\n  export MINIMAX_API_KEY='your-key'")
    return {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    }


def _encode_image(image_path: str) -> str:
    """Read local image file and return base64 data URI."""
    ext = os.path.splitext(image_path)[1].lower().lstrip(".")
    mime_map = {"jpg": "jpeg", "jpeg": "jpeg", "png": "png", "webp": "webp"}
    mime = mime_map.get(ext, "jpeg")
    with open(image_path, "rb") as f:
        raw = f.read()
    return f"data:image/{mime};base64,{base64.b64encode(raw).decode()}"


def generate_image(
    prompt: str,
    model: str = "image-01",
    aspect_ratio: str = "1:1",
    n: int = 1,
    response_format: str = "url",
    prompt_optimizer: bool = False,
    seed: int = None,
    subject_reference: list = None,
    output_format: str = "jpeg",
) -> dict:
    """Generate image(s). Returns API response dict."""
    if model in H3_MODELS:
        if seed is not None or subject_reference:
            raise SystemExit("H3 text-to-image does not support --seed or --subject-ref.")
        base = API_BASE.rstrip("/")
        if base == "https://api.minimaxi.com/v1":
            base = "https://api.minimax.cn/v1"
        # Do not replay generation requests, including redirects that preserve POST.
        resp = requests.post(
            f"{base}/images/generations",
            headers=_headers(),
            json={
                "model": model,
                "prompt": prompt,
                "aspect_ratio": aspect_ratio,
                "n": n,
                "response_format": "b64_json" if response_format == "base64" else response_format,
                "output_format": output_format,
                "disable_prompt_enhanced": not prompt_optimizer,
            },
            timeout=600,
            allow_redirects=False,
        )
        if not 200 <= resp.status_code < 300:
            try:
                message = resp.json()["error"]["message"]
            except (ValueError, KeyError, TypeError):
                message = resp.reason
            raise SystemExit(f"Image generation failed (HTTP {resp.status_code}): {message}")
        return resp.json()

    payload = {
        "model": model,
        "prompt": prompt,
        "aspect_ratio": aspect_ratio,
        "n": n,
        "response_format": response_format,
        "prompt_optimizer": prompt_optimizer,
    }
    if seed is not None:
        payload["seed"] = seed
    if subject_reference:
        payload["subject_reference"] = subject_reference

    resp = requests.post(
        f"{API_BASE}/image_generation",
        headers=_headers(),
        json=payload,
        timeout=120,
    )
    resp.raise_for_status()
    data = resp.json()

    base_resp = data.get("base_resp", {})
    if base_resp.get("status_code", 0) != 0:
        raise SystemExit(f"API Error [{base_resp.get('status_code')}]: {base_resp.get('status_msg')}")

    return data


def download_and_save(url: str, output_path: str):
    """Download image from URL and save."""
    resp = requests.get(url, timeout=60)
    resp.raise_for_status()
    with open(output_path, "wb") as f:
        f.write(resp.content)
    return len(resp.content)


def main():
    p = argparse.ArgumentParser(description="MiniMax Text-to-Image")
    p.add_argument("prompt", help="Image description")
    p.add_argument("-o", "--output", required=True, help="Output file path (.png/.jpg)")
    p.add_argument("--model", default="image-01", help="Model (default: image-01; text-only: MiniMax-H3-Image or MiniMax-H3-Image-Highspeed)")
    p.add_argument("--ratio", default="1:1", choices=ASPECT_RATIOS, help="Aspect ratio (default: 1:1)")
    p.add_argument("-n", "--count", type=int, default=1, choices=range(1, 11), help="Number of images (1-9, or 1-10 with H3)")
    p.add_argument("--seed", type=int, default=None, help="Random seed for reproducibility")
    p.add_argument("--optimize", action="store_true", help="Enable prompt auto-optimization")
    p.add_argument("--base64", action="store_true", help="Use base64 response instead of URL")
    p.add_argument("--subject-ref", default=None,
                   help="Reference image for character likeness (local path or URL, person only)")
    p.add_argument("--subject-type", default="character",
                   help="Subject reference type (default: character)")
    args = p.parse_args()

    output_format = Path(args.output).suffix.lower().lstrip(".")
    if args.model in H3_MODELS:
        if args.subject_ref or args.seed is not None:
            p.error("H3 text-to-image does not support --seed or --subject-ref.")
        if output_format not in {"jpeg", "jpg", "png", "webp"}:
            p.error("Use a .jpg, .jpeg, .png or .webp output file for H3.")
    elif args.count > 9:
        p.error("The selected model supports at most 9 images.")

    os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)

    subject_ref = None
    if args.subject_ref:
        ref_value = args.subject_ref
        if not ref_value.startswith(("http://", "https://", "data:")):
            ref_value = _encode_image(ref_value)
        subject_ref = [{"type": args.subject_type, "image_file": ref_value}]

    fmt = "base64" if args.base64 else "url"
    result = generate_image(
        prompt=args.prompt,
        model=args.model,
        aspect_ratio=args.ratio,
        n=args.count,
        response_format=fmt,
        prompt_optimizer=args.optimize,
        seed=args.seed,
        subject_reference=subject_ref,
        output_format=output_format,
    )

    if args.model in H3_MODELS:
        images = result.get("data")
        if not isinstance(images, list) or not images:
            raise SystemExit("H3 returned no image results.")
        image_key = "b64_json" if args.base64 else "url"
    else:
        meta = result.get("metadata", {})
        print(f"Generated: {meta.get('success_count', '?')} success, {meta.get('failed_count', '?')} failed")
        image_key = "image_base64" if args.base64 else "image_urls"
        images = [{image_key: value} for value in result.get("data", {}).get(image_key, [])]

    failed = 0
    for i, image in enumerate(images):
        if image.get("error") or not image.get(image_key):
            error = image.get("error") or {}
            print(f"Image {i}: {error.get('message', 'Missing image data')}", file=sys.stderr)
            failed += 1
            continue
        path = args.output if len(images) == 1 else _numbered_path(args.output, i)
        if args.base64:
            size = Path(path).write_bytes(base64.b64decode(image[image_key]))
        else:
            size = download_and_save(image[image_key], path)
        print(f"OK: {size} bytes -> {path}")
    if failed:
        raise SystemExit(f"{failed} of {len(images)} images failed.")


def _numbered_path(path: str, index: int) -> str:
    """Insert index before extension: out.png -> out-0.png"""
    base, ext = os.path.splitext(path)
    return f"{base}-{index}{ext}"


if __name__ == "__main__":
    main()
