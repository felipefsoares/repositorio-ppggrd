# Contrato: comandos de contas

Executados pelo responsável técnico, no ambiente do sistema (FR-005, FR-051):

```text
docker compose exec api python -m app.shared.cli <comando> [argumentos]
```

| Comando | Argumentos | Efeito |
|---------|------------|--------|
| `criar-conta` | `--nome`, `--email`, `--perfil administrador\|equipe` | Cria conta ativa |
| `ativar-conta` | `--email` | Libera o acesso |
| `desativar-conta` | `--email` | Recusa o acesso imediatamente, mesmo com token válido |
| `alterar-perfil` | `--email`, `--perfil` | Muda o perfil |
| `redefinir-senha` | `--email` | Troca a senha |

- `criar-conta` e `redefinir-senha` pedem a senha duas vezes no terminal, sem exibi-la. Mínimo de 12 caracteres.
- A senha não é aceita como argumento, para não ficar no histórico do terminal.
- Sucesso: mensagem em uma linha e código de saída 0. Falha (conta inexistente, e-mail já cadastrado, senhas
  diferentes): mensagem em stderr e código de saída 1.
