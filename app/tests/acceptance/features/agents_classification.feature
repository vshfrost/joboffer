# language: uk
Функціонал: Агенти — вид і назва за DCR-клієнтом
  Вид агента визначається за хостом redirect_uri й назвою клієнта; перше правило, що
  збіглося, перемагає. Хост — сам домен або його піддомен, але не схожий рядок.
  Назва «other» обрізається до 80 символів, а без назви береться id клієнта.

  Структура сценарію: Вид і назва агента
    Якщо клієнт "<назва>" з адресами "<адреси>" підключається
    Тоді агент має вид "<вид>" і назву "<показана назва>"

    Приклади:
      | назва                  | адреси                                         | вид         | показана назва |
      | Claude                 | https://claude.ai/api/mcp/auth_callback        | claude      | Claude         |
      | Моя назва              | https://claude.com/cb                          | claude      | Claude         |
      | Claude                 | https://www.claude.ai/cb                       | claude      | Claude         |
      | Claude                 | https://user@claude.ai:8443/cb                 | claude      | Claude         |
      | Mallory                | https://evilclaude.ai/cb                       | other       | Mallory        |
      | Mallory                | https://evil.com[BS]@claude.ai/cb              | other       | Mallory        |
      | Mallory                | https://claude.ai.evil.com/cb                  | other       | Mallory        |
      | Claude Code            | https://claude.ai/cb                           | claude_code | Claude Code    |
      | claude CODE (laptop)   | http://localhost:53682/callback                | claude_code | Claude Code    |
      | ChatGPT                | https://chatgpt.com/connector/redirect         | chatgpt     | ChatGPT        |
      | Some app               | https://platform.openai.com/apps/oauth         | chatgpt     | ChatGPT        |
      | Codex                  | https://chatgpt.com/cb                         | chatgpt     | ChatGPT        |
      | OpenAI CODEX CLI       | http://localhost:1455/auth/callback            | codex       | Codex          |
      | Cursor                 | http://localhost:53682/callback                | other       | Cursor         |
      | [SP]Cursor[SP]          | http://localhost:53682/callback              | other       | Cursor         |
      | Cursor                 | not a url                                      | other       | Cursor         |
      | Cursor                 | -                                              | other       | Cursor         |
      | Claude                 | https://evil.example/cb;https://claude.ai/cb   | claude      | Claude         |

  Структура сценарію: Без назви показується id клієнта
    Якщо клієнт "<назва>" з адресами "http://localhost/cb" підключається
    Тоді агент має вид "other" і назву "client-42"

    Приклади:
      | назва     |
      | (нема)    |
      | (порожня) |
      | (пробіли) |

  Структура сценарію: Довга назва обрізається до 80 символів
    Якщо клієнт з назвою з <довжина> символів "a" підключається
    Тоді агент має назву з <показано> символів

    Приклади:
      | довжина | показано |
      | 1       | 1        |
      | 79      | 79       |
      | 80      | 80       |
      | 81      | 80       |
      | 200     | 80       |
