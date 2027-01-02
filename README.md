# HexLedger

Controle financeiro pessoal com arquitetura hexagonal: as regras e os cálculos ficam em Python puro, separados do banco de dados, da API e da interface.

![Painel do HexLedger com saldo, despesas por mês, previsão e limites por categoria](docs/painel.png)

## O que ele faz

- **Resumo do mês:** receitas, despesas, saldo e taxa de poupança.
- **Despesas fixas:** são lançadas uma vez e se repetem todo mês, até serem encerradas.
- **Parcelamentos:** dividem o valor sem perder centavos e geram uma parcela por mês.
- **Limites por categoria:** avisam a partir de 80% do uso e quando o limite estoura.
- **Previsão de fechamento:** só os gastos variáveis seguem o ritmo diário; fixas, parcelas e lançamentos agendados entram uma vez.
- **Comparação justa:** o mês em andamento é comparado com o mesmo período do mês anterior.
- **Ver contas:** um botão que mostra na tela a fórmula por trás dos números.
- **Tratamento de dados:** uma chave inverte as cores da tela e abre a área que lê planilhas do Excel e CSV.
- **Exportação em CSV:** do mês ou do histórico, em um formato que o Excel em português abre direto.

![Janela de nova transação mostrando uma compra de R$ 1.000,00 dividida em 3 parcelas](docs/nova-transacao.png)

### Tratamento de dados

![Área de tratamento mostrando uma planilha com datas, valores e categorias padronizados](docs/tratamento.png)

Solte um arquivo `.xlsx` ou `.csv` com as colunas Data e Valor. O HexLedger:

1. **Extrai** os lançamentos, mesmo com título acima da tabela, colunas em outra ordem ou linha de total.
2. **Organiza** datas (`7 jan 2027`, `2027-01-07`), valores (`R$ -187,45`, `(64,80)`) e categorias (`saude` vira `Saúde`).
3. **Confere:** marca o que parece repetido e mostra o motivo de cada linha que não conseguiu ler.

O resultado pode ser baixado em CSV ou enviado para o painel. Para testar, rode a demonstração e clique em **Testar com um exemplo**.

## Como rodar

Você precisa de Python 3.9 ou mais novo e de Node.js 22.12 ou mais novo.

```bash
git clone https://github.com/Imthiagoaguiar/hex-finance.git
cd hex-finance/frontend
npm install
npm run demo
```

O comando inicia a API e abre o navegador com seis meses de dados de exemplo, recriados a cada início.

Para usar com seus próprios dados, rode `npm run dev`. Eles ficam em `backend/data/ledger.db`, só no seu computador e fora do Git.

## Arquitetura

As dependências apontam sempre para dentro: o domínio não conhece ninguém, a aplicação conhece só o domínio, e os adaptadores conhecem os dois.

```mermaid
flowchart LR
    ui["Interface<br>TypeScript"] -->|HTTP| api

    subgraph adapters
        api["http_api"]
        sqlite["sqlite_ledger"]
        files["spreadsheet_files<br>Excel e CSV"]
    end

    subgraph application
        ledger["Ledger<br>casos de uso"]
        port["LedgerRepository<br>porta"]
        cleaning["spreadsheet<br>tratamento"]
    end

    subgraph domain
        calc["Cálculos e entidades"]
    end

    api --> ledger
    api --> files
    api --> cleaning
    cleaning --> calc
    ledger --> port
    ledger --> calc
    sqlite -.->|implementa| port
```

```
backend/
├── src/
│   ├── domain/        # Entidades e cálculos, só com a biblioteca padrão
│   ├── application/   # Casos de uso, tratamento de planilhas e a porta do repositório
│   └── adapters/      # API HTTP, SQLite, arquivos do Excel e CSV, e demonstração
└── tests/
frontend/
└── src/               # Interface: envia os lançamentos e mostra os resultados
```

Para trocar o SQLite por outro banco, basta escrever um novo adaptador que implemente a porta [`LedgerRepository`](backend/src/application/ports.py). O domínio e os casos de uso não mudam.

## Decisões de cálculo

| Situação | Regra |
|---|---|
| Dinheiro | Sempre inteiro em centavos, para não haver erro de arredondamento de `float` |
| R$ 100,00 em 3x | R$ 33,34 + R$ 33,33 + R$ 33,33: o resto vai na primeira parcela |
| Compra no dia 31 | 31/01, 28/02, 31/03, 30/04: volta ao dia 31 quando o mês permite |
| Mês sem receitas | A taxa de poupança fica vazia, em vez de mostrar 0% |
| Média mensal | Usa só meses já fechados |
| "Mercado" e "mercado" | Contam como a mesma categoria |

Os cálculos estão em [`backend/src/domain/services/math.py`](backend/src/domain/services/math.py).

## Testes

```bash
cd backend
python3 -m pip install pytest
python3 -m pytest
```

Os testes cobrem os cálculos, os casos de uso, o tratamento de planilhas, o banco e a API, incluindo anos bissextos, divisão por zero e entradas inválidas.

Para checar os tipos da interface, rode `npm run check` dentro de `frontend/`.

## Tecnologias

- **Backend:** Python, usando só a biblioteca padrão (`sqlite3`, `http.server` e `zipfile` para ler o Excel), e pytest nos testes.
- **Frontend:** TypeScript e Vite, sem framework de interface.
