# 📚 Amigo Secreto — Clube do Livro (Link Secreto)

Sorteio de Amigo Secreto **100% à prova de spoilers**, sem cadastro, sem servidor e sem banco de dados.

Cada participante recebe um **link exclusivo** contendo o resultado criptografado com **AES-256-GCM** no fragmento `#` da URL (que nunca é enviado ao servidor). Ao abrir o link, aparece primeiro um **envelope lacrado** com o nome do dono do link, evitando spoilers até se o organizador clicar por acidente.

## Como usar

1. Copie o arquivo de exemplo:
   ```bash
   cp participantes.exemplo.json participantes.json
   ```
2. Edite `participantes.json` com o nome do clube, a URL do GitHub Pages e os participantes:
   - Pode listar só o nome (`"Maria"`), ou incluir opcionalmente `whatsapp` (com DDI+DDD, ex.: `"5511999990000"`) e `dica` (gênero/livro favorito que aparecerá para quem tirar essa pessoa).
3. Rode o sorteio:
   ```bash
   python3 sortear.py
   ```
4. O script **não imprime nenhum resultado** e gera dois arquivos locais (ignorados pelo `.gitignore`):
   - `links_para_enviar.html`: painel local com botões **"Copiar mensagem"** e **"Abrir no WhatsApp"** + checklist de envio.
   - `links_para_enviar.txt`: mesmas mensagens em texto puro.
5. Envie cada link no privado da respectiva pessoa — e abra o **seu próprio link** para descobrir quem você tirou!

## Privacidade

- `participantes.json`, `links_para_enviar.txt` e `links_para_enviar.html` estão listados no `.gitignore` para nunca irem ao repositório público.
- A página `index.html` publicada no GitHub Pages é totalmente estática e não armazena nenhum nome.
