"""One approved, public fixture. Interactive credentials stay in this process."""

import argparse
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

from patchwork.contract import Blocked, digest
from patchwork.proposal import parse_plan, prepare, preview_patch
from patchwork.providers import Gateway, send_https

ROOT = Path(__file__).resolve().parents[1]
CART = ROOT / "examples/cart"
PROMPT = "a614079b40738510e927365afe9fccc151e6c190c09275a2766cc886325ab7dd"
MODELS = {
    "openrouter": "nvidia/nemotron-3.5-lightning:free",
    "groq": "openai/gpt-oss-120b",
    "gemini": "gemini-3.1-flash-lite",
    "nvidia": "google/gemma-3-12b-it",
}
OPTIONS = {
    "openrouter": (
        "google/gemma-4-26b-a4b-it:free",
        "google/gemma-4-31b-it:free",
        "z-ai/glm-5.3:free",
    ),
    "nvidia": ("nvidia/nemotron-3.5-lightning-30b-a3b", "qwen/qwen4-35b-a3b"),
}


def fixture():
    prompt, sources = prepare(CART, "Fix item total", ["pricing.py"])
    if digest(prompt.encode()) != PROMPT:
        raise Blocked("PROMPT_CHANGED")
    return prompt, sources


def decode(raw, sources):
    # Some chat endpoints wrap a single JSON object in a Markdown code fence.
    fenced = re.fullmatch(r"```(?:json)?\s*\n(.*)\n```", raw.strip(), re.DOTALL)
    return parse_plan(fenced[1] if fenced else raw, sources)


def probe(route, key, *, approved, selected=None, send=send_https):
    if not approved or route not in MODELS or not key:
        raise Blocked("CONSENT_REQUIRED")
    prompt, sources = fixture()
    model = selected or MODELS[route]
    if model not in (MODELS[route], *OPTIONS.get(route, ())):
        raise Blocked("INVALID_MODEL")
    today = datetime.now(UTC).date()
    env = {
        "PATCHWORK_OFFLINE": "false",
        "PATCHWORK_FREE_ONLY": "true",
        "PATCHWORK_ENABLED_PROVIDERS": route,
        "PATCHWORK_ALLOWED_MODELS": f"{route}={model}",
        route.upper() + "_API_KEY": key,
    }
    review = {
        "model": model,
        "prompt_sha256": PROMPT,
        "key_sha256": digest(key.encode()),
        "feature": "text_json",
        "data_class": "public_demo",
        "reviewed": today.isoformat(),
        "expires": (today + timedelta(days=1)).isoformat(),
        "context_tokens": 4096,
        "free": True,
    }
    evidence = {
        "provider": route,
        "model": model,
        "date": today.isoformat(),
        "requests": 0,
        "prompt_sha256": PROMPT,
        "http": [],
        "status": "BLOCKED",
    }

    def count(dest, selected, credential, body, timeout):
        evidence["requests"] += 1
        reply = send(dest, selected, credential, body, min(35, timeout))
        evidence["http"].append(reply.status)
        return reply

    try:
        answer = Gateway(env, {route: review}, send=count).generate(
            prompt, lambda raw: decode(raw, sources)
        )
        patch = preview_patch(answer.value, sources, CART)
        reference = parse_plan(
            (ROOT / "examples/cart-response.json").read_text(encoding="utf-8"), sources
        )
        expected = preview_patch(reference, sources, CART)
        evidence.update(
            status="PROPOSED",
            patch_sha256=patch["patch_sha256"],
            matches_reference=patch["patch_sha256"] == expected["patch_sha256"],
            budget_tokens=answer.budget_tokens,
        )
    except Blocked as exc:
        evidence["reason"] = str(exc)
    return evidence


def main():
    import tkinter as tk
    from tkinter import ttk

    parser = argparse.ArgumentParser()
    parser.add_argument("--retry", action="store_true")
    retry = parser.parse_args().retry
    root = tk.Tk()
    root.title(
        "Patchwork  |  Retry NVIDIA + OpenRouter"
        if retry
        else "Patchwork  |  Free provider checks"
    )
    root.resizable(False, False)
    panel = ttk.Frame(root, padding=24)
    panel.grid()
    ttk.Label(panel, text="Test the public cart fixture", font=("Segoe UI", 17, "bold")).grid(
        row=0, column=0, columnspan=3, sticky="w"
    )
    ttk.Label(
        panel,
        text="Enter keys for free accounts only. Leave other rows blank. Keys stay in memory.",
    ).grid(row=1, column=0, columnspan=3, sticky="w", pady=8)
    entries, labels, models = {}, {}, {}
    for i, (route, model) in enumerate(MODELS.items(), 2):
        if retry and route not in OPTIONS:
            continue
        group = ttk.Frame(panel)
        group.grid(row=i, column=0, sticky="w", pady=5)
        ttk.Label(group, text=route.upper()).pack(anchor="w")
        models[route] = ttk.Combobox(
            group, values=(model, *OPTIONS.get(route, ())), width=41, state="readonly"
        )
        models[route].current(0)
        models[route].pack()
        entries[route] = ttk.Entry(panel, show="*", width=34)
        entries[route].grid(row=i, column=1, padx=10)
        labels[route] = ttk.Label(panel, text="Waiting", width=27)
        labels[route].grid(row=i, column=2, sticky="w")
    ttk.Label(
        panel, text="Only this prompt and one possible format reminder can leave your machine."
    ).grid(row=6, column=0, columnspan=3, sticky="w", pady=8)
    ttk.Label(
        panel, text=fixture()[0], wraplength=690, justify="left", foreground="#38566a"
    ).grid(row=7, column=0, columnspan=3, sticky="w")
    consent = tk.BooleanVar()
    ttk.Checkbutton(
        panel,
        text="I approve the displayed providers with keys above for this free demo. No paid overages.",
        variable=consent,
    ).grid(row=8, column=0, columnspan=3, sticky="w", pady=12)
    pool = ThreadPoolExecutor(4)
    pending = {}
    results = {}

    def poll():
        for route, future in list(pending.items()):
            if not future.done():
                continue
            del pending[route]
            if future.exception():
                labels[route].configure(text="Stopped safely")
                continue
            row = results[route] = future.result()
            labels[route].configure(
                text=row.get("reason")
                or ("Exact fix" if row["matches_reference"] else "Other valid proposal")
            )
            out = ROOT / "dist" / ("live-retry.json" if retry else "live-cart.json")
            out.parent.mkdir(exist_ok=True)
            out.write_text(json.dumps(results, indent=2), encoding="utf-8")
        if pending:
            root.after(300, poll)
        else:
            button.configure(state="normal", text="Test entered keys")

    def run():
        if not consent.get():
            button.configure(text="Confirm free use above")
            return
        for route, entry in entries.items():
            key = entry.get().strip()
            entry.delete(0, "end")
            if key:
                labels[route].configure(text="Checking…")
                pending[route] = pool.submit(
                    probe, route, key, approved=True, selected=models[route].get()
                )
        consent.set(False)
        button.configure(state="disabled")
        poll()

    button = ttk.Button(panel, text="Test entered keys", command=run)
    button.grid(row=9, column=0, columnspan=3, sticky="ew")
    root.mainloop()
    pool.shutdown(wait=False, cancel_futures=True)


if __name__ == "__main__":
    main()
