# DAVIS PAY — MVP de carteira digital e gestão comercial

Projeto demonstrativo full-stack. Todas as movimentações usam saldo fictício local e **não movimentam dinheiro real**.

## Stack
- Python 3.10+
- Flask
- SQLite
- HTML, CSS e JavaScript responsivos
- PWA instalável em Android, iPhone/iPad compatível e computadores; TVs não são alvo de suporte
- QR Code com a biblioteca `qrcode`
- Chart.js para o gráfico administrativo

## Executar localmente
```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# Linux/macOS/Termux: source .venv/bin/activate
pip install -r requirements.txt
python app.py
```
Acesse `http://127.0.0.1:5000`.

O banco `davis_pay.db` e as contas demonstrativas são criados automaticamente na primeira execução.

## Contas de demonstração
| Perfil | E-mail | Senha |
|---|---|---|
| Administrador | admin@davispay.demo | Admin123! |
| Comerciante | comerciante@davispay.demo | Demo123! |
| Cliente | cliente@davispay.demo | Demo123! |
| Comerciante parceiro | loja@davispay.demo | Demo123! |

## Funcionalidades do MVP
- Cadastro e login com hash de senha.
- Sessões e controle de acesso por perfil.
- Carteira com saldo fictício e extrato.
- Transferência entre usuários.
- Cadastro de estabelecimentos.
- Painel comercial e recebimentos.
- Transferência entre contas comerciais.
- Geração de QR Code e pagamento de cobrança simulada.
- Painel administrativo, lista de usuários, volume e gráfico.
- Banco SQLite com tabelas de usuários, comerciantes, transações e cobranças QR.

## Compatibilidade e instalação (PWA)
A interface é responsiva para celulares Android, iPhone/iPad e computadores Windows, macOS e Linux com navegador moderno. TVs não são alvo de suporte.

Depois de publicar em HTTPS, o navegador compatível poderá oferecer **Instalar aplicativo** ou **Adicionar à tela inicial**. No iPhone/iPad, use Compartilhar → Adicionar à Tela de Início no Safari. O service worker mantém apenas arquivos estáticos em cache; páginas autenticadas, saldos, extratos, cobranças e operações nunca são armazenados offline. É necessário estar conectado à internet para usar as funções da carteira.

## Publicação para demonstração
Este pacote ainda não está publicado na internet. Para publicar, suba o projeto em um repositório Git e conecte-o a um serviço de hospedagem Python (por exemplo, Render ou Railway). Configure:
- `SECRET_KEY`: chave aleatória longa e privada.
- `COOKIE_SECURE=1` quando estiver usando HTTPS.
- comando de inicialização: `gunicorn app:app`.

**Importante:** para produção, substitua SQLite por PostgreSQL, use armazenamento persistente, HTTPS, backups, limitação de tentativas, logs, monitoramento, gestão de segredos e testes automatizados. Antes de qualquer uso financeiro real, será necessária uma arquitetura de pagamentos regulada, integração com instituição habilitada, controles antifraude, KYC/AML, auditoria e revisão jurídica e de segurança. Não conecte este MVP diretamente a dinheiro real.

## Estrutura
```
davis_pay_mvp/
├── app.py
├── requirements.txt
├── .env.example
├── davis_pay.db        # criado ao executar
├── templates/
└── static/
    ├── manifest.webmanifest
    ├── service-worker.js
    ├── icons/davis-pay.svg
    ├── css/style.css
    ├── js/app.js
    └── qrcodes/
```

## Direitos autorais
© 2026 David Ismael Costa Vitor Santos. Todos os direitos reservados.
DAVIS PAY é um nome de projeto demonstrativo. Verifique disponibilidade de marca e domínio antes de uso comercial.
