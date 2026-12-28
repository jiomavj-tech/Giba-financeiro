# Regressão (dados exclusivamente fictícios)
Execute na raiz do repositório:
- `node tests/regression.mjs`: sintaxe, células CSV e política de cache.
- `python -m pip install playwright` e `python -m playwright install chromium`.
- `python tests/browser.py`: IndexedDB, CSV, backup cifrado, reabertura offline (360/400/1200 px).
- `python tests/restaurar.py`: restauração/undo de fotos, recarga e falha de gravação (360/400 px).
- `python tests/mei-anos.py`: exercícios independentes, migração, prévia anual e teto proporcional (360/400 px).
- `python tests/ofx.py`: prévia, rejeições, deduplicação e classificação preservada (360/400 px).

O servidor dos testes é local e cada cenário usa um perfil de navegador novo. Não use o perfil real, extratos, comprovantes ou backups do usuário.
A CI não publica. Antes de atualizar o app utilizado no aparelho, faça e confira um backup privado completo no próprio aparelho, inclusive fotos, conforme LEIA-ME.txt. Não limpe os dados do navegador.

- `python tests/durable.py`: falha simulada de gravação OFX, nova tentativa, validação de extrato no backup e migração de dados legados. A CI também reproduz os defeitos na versão-base 10.4 em outro perfil sintético.

- `python tests/storage.py`: fila IndexedDB imutável, indicação de gravação, falha simulada, migração e proteção contra banco principal ausente. A CI reproduz em perfil fictício os defeitos da 10.4. Não simula uso simultâneo entre abas; mantenha uma aba.

- `python tests/payments.py`: baixa e exclusão com comprovante, falha e retry, recuperação de interrupção antes/depois da confirmação. CI reproduz defeitos da 10.6.

- `python tests/backup-photos.py`: vínculo legado, backup parcial, restauração de 301 fotos sintéticas, aviso e desfazer; CI reproduz defeitos da V10.7.

- `python tests/restore-crash.py`: interrupção restauração/undo antes/depois de commit, reconciliação na abertura em perfis sintéticos; CI reproduz defeitos da 10.8.

- `python tests/v11.py`: planilha CSV (empresa e pessoal) sem duplicar, entradas a confirmar, busca por nome/valor/categoria, resumo anual por conta e categoria com CSV/relatório e aviso de devolução compensada.
