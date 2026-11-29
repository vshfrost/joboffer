# language: uk
Функціонал: Формат роботи за позначкою ATS

  Структура сценарію: Позначка ATS перетворюється на формат роботи
    Якщо ATS віддає позначку формату "<позначка>"
    Тоді формат роботи — "<формат>"

    Приклади:
      | позначка    | формат  |
      | Remote      | remote  |
      | Hybrid      | hybrid  |
      | OnSite      | onsite  |
      | on-site     | onsite  |
      | ON_SITE     | onsite  |
      | [SP]hybrid  | hybrid  |
      | Unspecified | -       |
      | (нема)      | -       |
