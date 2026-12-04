#!/usr/bin/env python3
"""
Sorteador de Amigo Secreto sem spoilers.

Gera uma permutação caótica (derangement) criptograficamente segura usando
`secrets`, criptografa cada resultado com AES-256-GCM dentro do fragmento `#`
da URL e gera os arquivos locais `links_para_enviar.txt` e
`links_para_enviar.html` sem nunca exibir quem tirou quem.
"""

from __future__ import annotations

import argparse
import base64
import html
import json
import re
import secrets
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


@dataclass(frozen=True)
class Participant:
    nome: str
    whatsapp: str = ""
    dica: str = ""


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _clean_phone(raw: str) -> str:
    return re.sub(r"\D+", "", raw or "")


def parse_participants(raw_items: list[Any]) -> list[Participant]:
    if not isinstance(raw_items, list):
        raise ValueError("O campo 'participantes' deve ser uma lista.")

    participants: list[Participant] = []
    seen_lower: set[str] = set()

    for idx, item in enumerate(raw_items, start=1):
        if isinstance(item, str):
            nome = item.strip()
            whatsapp = ""
            dica = ""
        elif isinstance(item, dict):
            nome = str(item.get("nome", "")).strip()
            whatsapp = _clean_phone(str(item.get("whatsapp", "")))
            dica = str(item.get("dica", "")).strip()
        else:
            raise ValueError(f"Participante #{idx} em formato inválido.")

        if not nome:
            raise ValueError(f"Participante #{idx} está sem nome.")

        key = nome.casefold()
        if key in seen_lower:
            raise ValueError(f"Nome duplicado encontrado: '{nome}'. Use sobrenomes para diferenciar.")
        seen_lower.add(key)

        participants.append(Participant(nome=nome, whatsapp=whatsapp, dica=dica))

    if len(participants) < 2:
        raise ValueError("São necessários pelo menos 2 participantes para o sorteio.")

    return participants


def generate_derangement(participants: list[Participant]) -> list[tuple[Participant, Participant]]:
    """
    Gera um derangement uniformemente aleatório (ninguém tira a si mesmo)
    usando rejection sampling com `secrets.SystemRandom`.
    Retorna pares na mesma ordem da lista original de `participants` (nunca na
    ordem do ciclo, evitando qualquer pista sobre a permutação).
    """
    n = len(participants)
    if n < 2:
        raise ValueError("São necessários pelo menos 2 participantes.")

    rng = secrets.SystemRandom()
    indices = list(range(n))

    while True:
        perm = indices[:]
        rng.shuffle(perm)
        if all(perm[i] != i for i in range(n)):
            break

    pairs = [(participants[i], participants[perm[i]]) for i in range(n)]

    # Verificação de invariantes (fail-closed)
    givers = [g.nome for g, _ in pairs]
    receivers = [r.nome for _, r in pairs]
    assert len(pairs) == n
    assert set(givers) == set(receivers)
    assert all(g.nome != r.nome for g, r in pairs)

    return pairs


def encrypt_envelope(
    giver: Participant,
    receiver: Participant,
    *,
    clube: str = "Clube do Livro",
    data_troca: str = "",
    valor_sugerido: str = "",
) -> str:
    payload: dict[str, str] = {
        "f": giver.nome,
        "t": receiver.nome,
    }
    if clube.strip():
        payload["c"] = clube.strip()
    if receiver.dica.strip():
        payload["h"] = receiver.dica.strip()
    if data_troca.strip():
        payload["d"] = data_troca.strip()
    if valor_sugerido.strip():
        payload["v"] = valor_sugerido.strip()

    plaintext = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    key = secrets.token_bytes(32)
    iv = secrets.token_bytes(12)
    ciphertext = AESGCM(key).encrypt(iv, plaintext, None)

    return "v1." + _b64url_encode(key + iv + ciphertext)


def build_link(base_url: str, token: str) -> str:
    clean_base = base_url.strip()
    if not clean_base:
        raise ValueError("Defina 'base_url' no JSON ou via --base-url.")
    if not clean_base.endswith("/"):
        clean_base += "/"
    return f"{clean_base}#{token}"


def build_message(giver_name: str, clube: str, link: str) -> str:
    return (
        f"Oi, {giver_name}! 📚\n"
        f"O sorteio do Amigo Secreto ({clube}) já foi feito!\n\n"
        f"Abra o seu envelope secreto aqui:\n"
        f"{link}\n\n"
        f"🤫 Só você consegue ver quem tirou (nem quem organizou sabe!)."
    )


def build_whatsapp_url(phone: str, message: str) -> str:
    encoded = quote(message, safe="")
    if phone:
        return f"https://wa.me/{phone}?text={encoded}"
    return f"https://wa.me/?text={encoded}"


def render_txt(entries: list[dict[str, str]], clube: str) -> str:
    lines = [
        f"=== LINKS DO AMIGO SECRETO — {clube} ===",
        "Nenhum resultado aparece em texto claro aqui. Envie cada mensagem no privado da pessoa.",
        "",
    ]
    for entry in entries:
        lines.append(f"--- {entry['nome']} ---")
        lines.append(entry["mensagem"])
        lines.append(f"Atalho WhatsApp: {entry['wa_url']}")
        lines.append("")
    return "\n".join(lines)


def render_dashboard_html(entries: list[dict[str, str]], clube: str) -> str:
    safe_club = html.escape(clube)
    cards_html = []

    for idx, entry in enumerate(entries):
        safe_name = html.escape(entry["nome"])
        safe_msg_attr = html.escape(entry["mensagem"], quote=True)
        safe_wa_url = html.escape(entry["wa_url"], quote=True)
        has_phone = bool(entry["whatsapp"])
        wa_label = "💬 Enviar no WhatsApp" if has_phone else "💬 Escolher no WhatsApp"

        cards_html.append(
            f"""
      <div class="row" data-id="{idx}">
        <label class="check-wrap">
          <input type="checkbox" class="sent-check" data-id="{idx}" />
          <span class="name">{safe_name}</span>
        </label>
        <div class="actions">
          <button type="button" class="btn copy-btn" data-msg="{safe_msg_attr}">📋 Copiar mensagem</button>
          <a class="btn wa-btn" href="{safe_wa_url}" target="_blank" rel="noopener noreferrer">{wa_label}</a>
        </div>
      </div>"""
        )

    joined_cards = "\n".join(cards_html)

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Painel de Envio — {safe_club}</title>
  <style>
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: #f5efe4;
      color: #2a241f;
      margin: 0;
      padding: 28px 16px;
    }}
    .wrap {{
      max-width: 720px;
      margin: 0 auto;
    }}
    h1 {{
      font-family: Georgia, serif;
      color: #24473b;
      margin-bottom: 6px;
    }}
    .sub {{
      color: #6e6357;
      margin-bottom: 22px;
      font-size: 0.95rem;
    }}
    .row {{
      background: #fffdf8;
      border: 1px solid #e2d6c3;
      border-radius: 14px;
      padding: 14px 16px;
      margin-bottom: 10px;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
    }}
    .row.done {{
      opacity: 0.62;
      background: #f0ece3;
    }}
    .row.done .name {{
      text-decoration: line-through;
    }}
    .check-wrap {{
      display: flex;
      align-items: center;
      gap: 10px;
      cursor: pointer;
      font-weight: 700;
      font-size: 1.05rem;
    }}
    .check-wrap input {{
      width: 19px;
      height: 19px;
      accent-color: #24473b;
    }}
    .actions {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
    }}
    .btn {{
      border: 1px solid #d5c7b2;
      background: #fff;
      color: #2a241f;
      border-radius: 10px;
      padding: 9px 13px;
      font-size: 0.88rem;
      font-weight: 600;
      cursor: pointer;
      text-decoration: none;
    }}
    .btn:hover {{
      background: #f7f2e8;
    }}
    .wa-btn {{
      background: #24473b;
      border-color: #24473b;
      color: #fff;
    }}
    .wa-btn:hover {{
      background: #19332a;
    }}
    .tip {{
      margin-top: 20px;
      font-size: 0.85rem;
      color: #6e6357;
    }}
  </style>
</head>
<body>
  <div class="wrap">
    <h1>📚 Painel de Envio — {safe_club}</h1>
    <p class="sub">
      Este arquivo é <strong>apenas local</strong> e não contém nenhum resultado em texto claro.
      Envie cada link no privado da pessoa e marque o checkbox conforme for enviando.
      Para descobrir quem você tirou, abra o seu próprio link!
    </p>
    {joined_cards}
    <p class="tip">
      Dica: os checkboxes ficam salvos no seu navegador local.
    </p>
  </div>
  <script>
    const storageKey = "amigo_secreto_sent_v1";
    const saved = JSON.parse(localStorage.getItem(storageKey) || "{{}}");

    document.querySelectorAll(".sent-check").forEach((cb) => {{
      const id = cb.dataset.id;
      const row = cb.closest(".row");
      if (saved[id]) {{
        cb.checked = true;
        row.classList.add("done");
      }}
      cb.addEventListener("change", () => {{
        saved[id] = cb.checked;
        row.classList.toggle("done", cb.checked);
        localStorage.setItem(storageKey, JSON.stringify(saved));
      }});
    }});

    document.querySelectorAll(".copy-btn").forEach((btn) => {{
      btn.addEventListener("click", async () => {{
        const msg = btn.dataset.msg;
        await navigator.clipboard.writeText(msg);
        const orig = btn.textContent;
        btn.textContent = "✅ Copiado!";
        setTimeout(() => (btn.textContent = orig), 1600);
      }});
    }});
  </script>
</body>
</html>
"""


def run_draw(
    config: dict[str, Any],
    *,
    base_url_override: str | None = None,
    output_dir: Path,
) -> tuple[Path, Path, int]:
    clube = str(config.get("clube") or "Clube do Livro").strip()
    base_url = (base_url_override or str(config.get("base_url") or "")).strip()
    data_troca = str(config.get("data_troca") or "").strip()
    valor_sugerido = str(config.get("valor_sugerido") or "").strip()

    participants = parse_participants(config.get("participantes", []))
    pairs = generate_derangement(participants)

    entries: list[dict[str, str]] = []
    for giver, receiver in pairs:
        token = encrypt_envelope(
            giver,
            receiver,
            clube=clube,
            data_troca=data_troca,
            valor_sugerido=valor_sugerido,
        )
        link = build_link(base_url, token)
        message = build_message(giver.nome, clube, link)
        wa_url = build_whatsapp_url(giver.whatsapp, message)
        entries.append(
            {
                "nome": giver.nome,
                "whatsapp": giver.whatsapp,
                "link": link,
                "mensagem": message,
                "wa_url": wa_url,
            }
        )

    txt_path = output_dir / "links_para_enviar.txt"
    html_path = output_dir / "links_para_enviar.html"

    txt_path.write_text(render_txt(entries, clube), encoding="utf-8")
    html_path.write_text(render_dashboard_html(entries, clube), encoding="utf-8")

    return txt_path, html_path, len(entries)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Realiza o sorteio do Amigo Secreto sem spoilers e gera links criptografados."
    )
    parser.add_argument(
        "--input",
        default="participantes.json",
        help="Arquivo JSON com a lista de participantes (padrão: participantes.json)",
    )
    parser.add_argument(
        "--base-url",
        default=None,
        help="URL base da página no GitHub Pages (sobrescreve o valor do JSON)",
    )
    parser.add_argument(
        "--output-dir",
        default=".",
        help="Diretório de saída para os arquivos gerados (padrão: pasta atual)",
    )
    args = parser.parse_args()

    input_path = Path(args.input)
    if not input_path.exists():
        print(
            f"Erro: arquivo '{input_path}' não encontrado.\n"
            f"Copie 'participantes.exemplo.json' para 'participantes.json', preencha os nomes e rode novamente.",
            file=sys.stderr,
        )
        return 1

    try:
        config = json.loads(input_path.read_text(encoding="utf-8"))
        txt_path, html_path, count = run_draw(
            config,
            base_url_override=args.base_url,
            output_dir=Path(args.output_dir),
        )
    except Exception as exc:
        print(f"Erro no sorteio: {exc}", file=sys.stderr)
        return 1

    if count == 2:
        print("⚠️ Aviso: com apenas 2 participantes, cada pessoa tirará a outra.")

    print(f"✅ Sorteio concluído com sucesso para {count} participantes!")
    print("🤫 Nenhum resultado foi exibido ou gravado em texto claro.")
    print(f"📄 Mensagens prontas: {txt_path.resolve()}")
    print(f"🌐 Painel local de envio: {html_path.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
