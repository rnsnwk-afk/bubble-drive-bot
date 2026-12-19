<p align="center">
  <a id="top"></a>
  <picture>
    <source media="(max-width: 576px) and (prefers-color-scheme: light)" srcset="docs/readme/compact-light.svg">
    <source media="(max-width: 576px)" srcset="docs/readme/compact.svg">
    <source media="(prefers-color-scheme: light)" srcset="docs/readme/cover-light.svg">
    <img src="docs/readme/cover.svg" alt="Bubble Drive — Файлы и папки в Telegram" width="100%">
  </picture>
</p>

<p align="center">
  <a href="https://t.me/BubbleDriveBot"><img src="docs/readme/demo-sky.svg" alt="Демо" width="105"></a> &nbsp;
  <a href="#start"><img src="docs/readme/start.svg" alt="Запуск" width="112"></a> &nbsp;
  <a href="https://rnsnwk-afk.github.io/bubble-drive-bot/"><img src="docs/showcase/site.svg" alt="Обзор" width="115"></a>
</p>

<p align="center"><strong>Облачное хранилище на серверах Telegram: папки, поиск, ссылки, Premium и ключ восстановления аккаунта.</strong></p>

<p align="center">
  <a href="https://github.com/rnsnwk-afk/bubble-drive-bot/actions/workflows/tests.yml"><img src="https://github.com/rnsnwk-afk/bubble-drive-bot/actions/workflows/tests.yml/badge.svg" alt="tests"></a>
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/aiogram-3.x-2CA5E0?logo=telegram&logoColor=white" alt="aiogram 3">
  <img src="https://img.shields.io/badge/Telegram_Stars-F5B700?logo=telegram&logoColor=white" alt="Telegram Stars">
  <img src="https://img.shields.io/badge/Telegram-Mini_App-26A5E4?logo=telegram&logoColor=white" alt="Mini App">
  <img src="https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white" alt="SQLite">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-View_and_Reference-lightgrey" alt="View and Reference License"></a>
</p>

<p align="center">
  <a href="#stats">Статистика</a> · <a href="https://github.com/rnsnwk-afk/bubble-drive-bot/discussions">Обсуждения</a> · <a href="https://github.com/rnsnwk-afk/bubble-drive-bot/releases">Релизы</a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/bubble-drive-bot/#flow"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/demo-light.svg"><img src="docs/showcase/demo.svg" alt="Загрузить → Разложить → Поделиться" width="100%"></picture></a>
</p>

<p align="center"><b>Попробовать:</b> <a href="https://t.me/BubbleDriveBot">@BubbleDriveBot</a>. Пришли боту любой файл или открой Mini App кнопкой меню. Premium можно включить демо-кнопкой без оплаты.</p>

## <a><img src="docs/readme/folder.svg" width="35" alt="" align="absmiddle"></a>Скриншоты

<p align="center"><img src="docs/screens.png" width="100%" alt="Mini App"></p>

## <a><img src="docs/readme/folder.svg" width="35" alt="" align="absmiddle"></a>Описание

Бот-облако: кидаешь в чат любые файлы, они раскладываются по папкам, а управление идёт в Mini App. Сами файлы лежат на серверах Telegram, бот хранит только `file_id` и метаданные. Поэтому сохранение мгновенное, размер до 2 ГБ, а диск сервера почти не занят.

## <a><img src="docs/readme/star.svg" width="35" alt="" align="absmiddle"></a>Возможности

**В чате:**
- Документы, фото, видео, музыка, голосовые и кружки сохраняются в выбранную папку.
- Альбом из нескольких файлов получает один ответ, а не десять.
- Под ответом есть кнопки «Открыть» и «Отменить» (удалить только что сохранённое).
- Если просто написать текст, бот ищет файлы по названию и присылает их кнопкой.
- Ссылка `t.me/<бот>?start=s_…` отдаёт файл другу, а он может сохранить его себе в облако.
- Если место кончилось, бот объясняет, сколько занято, и предлагает Premium.

**Mini App** в индустриально-каталожном стиле:
- светлый холст `#f6f8f7`, волосяные линии `#e5e5e5`, нулевые скругления;
- тонкий Inter: 100–200 для крупных цифр, 300 для текста;
- тёмная полоса `#0f0e12` как витрина для главной цифры;
- никаких теней и градиентов, единственный цвет (янтарь) только для предупреждений.

| Экран | Что там |
|---|---|
| Обзор | Сколько занято и полоса лимита, категории (фото, видео, документы, аудио) с количеством и объёмом, недавние файлы, куда сейчас идёт загрузка |
| Файлы | Хлебные крошки, папки-стикеры, сортировка по дате, имени и размеру, поиск по всему диску, «Загружать сюда» |
| Файл | Превью, сведения о файле, «Отправить в чат», ссылка (скопировать, переслать, закрыть), переименование, перемещение по дереву папок, избранное, удаление в два нажатия |
| Избранное | Отмеченные файлы |
| Профиль | Хранилище, Premium за Telegram Stars, история оплат, FAQ |

Анимации спокойные, без пружин, «машинные»: двигаются только `transform` и `opacity`, страница никогда не шире экрана, при `prefers-reduced-motion` движение отключается. Основной текст 15 px вместо 13 px из референса: на телефоне тонкий шрифт 13 px плохо читается.

## <a><img src="docs/readme/key.svg" width="35" alt="" align="absmiddle"></a>Ключ восстановления

Если аккаунт Telegram потерян, облако можно перенести на новый аккаунт.

1. В профиле нажми «Создать ключ». Ключ вида `BD-XXXXX-XXXXX-XXXXX-XXXXX-XXXXX-XXXXX` (150 случайных бит) показывается один раз. Сервер хранит только SHA-256 от ключа и последние 5 символов для подсказки.
2. На новом аккаунте открой профиль → «Восстановить по ключу» (или команда `/restore`) и введи ключ. Регистр, пробелы и похожие символы (O/0, I/L/1) не важны.
3. Приложение покажет, что найдено: файлы, папки, объём, оплаты, Premium. После подтверждения всё переносится одной транзакцией: файлы, папки, ссылки для друзей (продолжают работать), Premium и история оплат.

Если на новом аккаунте уже есть файлы, восстановленные кладутся в отдельную папку «Восстановлено ДД.ММ.ГГГГ», так что ничего не смешивается и не перезаписывается.

Защита: использованный ключ сразу перестаёт работать, и новому аккаунту выдаётся свежий. Старому аккаунту приходит уведомление о переносе. Не больше 5 попыток ввода за 15 минут. Создать новый ключ значит отключить старый.

## <a><img src="docs/readme/shield.svg" width="35" alt="" align="absmiddle"></a>Безопасность

- **initData.** Каждый запрос API подписан Telegram (HMAC-SHA256) и проверяется на свежесть. `user_id` берётся только из подписи, а все запросы к базе ограничены этим пользователем. Тесты проверяют, что чужие файлы и папки нельзя увидеть, переименовать, удалить, расшарить или переслать.
- **Превью.** Тег `<img>` не умеет отправлять заголовки, поэтому превью отдаются по подписанным HMAC ссылкам на 1 час. Подделать ссылку или подставить в неё чужой ID нельзя.
- **Квота атомарна.** Проверка лимита и добавление файла идут одной транзакцией (`UPDATE … WHERE used + size <= limit`). 10 одновременных загрузок не превысят лимит, и это тоже покрыто тестом.
- **Удаление папки.** Папка удаляется со всем содержимым, только если клиент подтвердил точное число файлов и подпапок. Если что-то поменялось, удаление не выполнится.
- **Premium.** Платёж применяется ровно один раз (статус заказа и продление меняются в одной транзакции). На pre-checkout сверяются владелец заказа, его токен, валюта и сумма.
- **Ссылки.** Токен из 96 случайных бит, ссылку можно закрыть в любой момент. Бот пишет только тем, кто сам открыл его или ссылку.
- **Ограничения:** 90 действий в минуту, 500 папок, вложенность до 8 уровней, отправка в чат не чаще раза в 1,5 с.

<a id="start"></a>

## <a><img src="docs/readme/terminal.svg" width="35" alt="" align="absmiddle"></a>Запуск

```bash
pip install -r requirements.txt
cp .env.example .env        # BOT_TOKEN, ADMIN_IDS
./run.sh                    # туннель Cloudflare + бот; кнопка «Drive» появится в меню
```

`run.sh` работает как сторож. Временный туннель Cloudflare не переживает обрывов сети, поэтому скрипт раз в минуту проверяет публичный адрес. Если адрес умер, скрипт поднимает новый туннель и перезапускает бота, а кнопка меню обновляется сама. Если в `.env` задан `WEBAPP_URL` (свой домен), сторож не нужен, и бот просто запускается.

Для продакшена задай свой домен в `WEBAPP_URL` и проксируй его через nginx или caddy с HTTPS на `WEBAPP_PORT`.

## <a><img src="docs/readme/check.svg" width="35" alt="" align="absmiddle"></a>Тесты

```bash
python -m unittest -v tests.test_drive   # 25 тестов: квота, папки, ссылки, ключ восстановления, изоляция, initData, превью, обработчики чата
python -m tests.preview preview/         # скриншоты Mini App на тестовых данных, без Telegram
```

## <a><img src="docs/readme/folder.svg" width="35" alt="" align="absmiddle"></a>Структура

```
bot/
  main.py              бот + веб-сервер Mini App в одном процессе
  webapp.py            API, проверка initData, подписанные превью
  services/drive.py    квоты, извлечение файлов из сообщений, отправка, Stars
  handlers/user.py     загрузка, альбомы, отмена, поиск, ссылки, оплата
  db.py                SQLite: пользователи, папки, файлы, заказы
webapp/                index.html, static/app.css, static/app.js
tools/banner.html      исходник баннера для /start
```

<details>
<summary>Баннер проекта</summary>

<p align="center"><img src="docs/banner.png" width="720" alt="Bubble Drive"></p>

</details>

---

<p align="center">
  <a href="https://t.me/cunemu"><img src="docs/readme/dm-sky.svg" alt="Написать в Telegram" width="222"></a>
</p>

<p align="center">
  <img src="docs/showcase/line.svg" alt="" width="100%">
</p>

<a id="stats"></a>

<details>
<summary><strong>Статистика проекта · языки, коммиты и календарь</strong></summary>

<p align="center">
  <a href="https://github.com/rnsnwk-afk/bubble-drive-bot/stargazers"><img src="https://img.shields.io/github/stars/rnsnwk-afk/bubble-drive-bot?style=flat&amp;label=%D0%B7%D0%B2%D1%91%D0%B7%D0%B4%D1%8B&amp;labelColor=202E3D&amp;color=68dbfa" alt="Звёзды GitHub"></a>
  <a href="https://github.com/rnsnwk-afk/bubble-drive-bot/forks"><img src="https://img.shields.io/github/forks/rnsnwk-afk/bubble-drive-bot?style=flat&amp;label=%D1%84%D0%BE%D1%80%D0%BA%D0%B8&amp;labelColor=202E3D&amp;color=68dbfa" alt="Форки GitHub"></a>
  <a href="https://github.com/rnsnwk-afk/bubble-drive-bot/commits/main/"><img src="https://img.shields.io/github/last-commit/rnsnwk-afk/bubble-drive-bot/main?style=flat&amp;label=%D0%BA%D0%BE%D0%BC%D0%BC%D0%B8%D1%82&amp;labelColor=202E3D&amp;color=68dbfa" alt="Последнее изменение в main"></a>
  <a href="https://github.com/rnsnwk-afk/bubble-drive-bot/tree/main"><img src="https://img.shields.io/github/repo-size/rnsnwk-afk/bubble-drive-bot?style=flat&amp;label=%D1%80%D0%B0%D0%B7%D0%BC%D0%B5%D1%80&amp;labelColor=202E3D&amp;color=68dbfa" alt="Размер репозитория"></a>
  <a href="https://github.com/rnsnwk-afk/bubble-drive-bot/releases"><img src="https://img.shields.io/github/downloads/rnsnwk-afk/bubble-drive-bot/total?style=flat&amp;label=%D0%B7%D0%B0%D0%B3%D1%80%D1%83%D0%B7%D0%BA%D0%B8&amp;labelColor=202E3D&amp;color=68dbfa" alt="Загрузки вложений релизов"></a>
  <a href="https://github.com/rnsnwk-afk/bubble-drive-bot/actions"><img src="https://github.com/rnsnwk-afk/bubble-drive-bot/actions/workflows/pages/pages-build-deployment/badge.svg" alt="Публикация сайта"></a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/bubble-drive-bot/#stats"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/chart-light.svg"><img src="docs/showcase/chart.svg" alt="11 коммитов в main. Языки проекта — Python, JavaScript, CSS, HTML, Shell" width="100%"></picture></a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/bubble-drive-bot/#stats"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/grid-light.svg"><img src="docs/showcase/grid.svg" alt="Календарь активности. Активных дней — 3, рекорд подряд — 1" width="100%"></picture></a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/bubble-drive-bot/#stats"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/events-light.svg"><img src="docs/showcase/events.svg" alt="Коммиты за последние 30 дней — 11" width="100%"></picture></a>
</p>

<p align="center">
  <a href="https://github.com/rnsnwk-afk/bubble-drive-bot/tree/main"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/terminal-light.svg"><img src="docs/showcase/terminal.svg" alt="Клонировать bubble-drive-bot через Git" width="100%"></picture></a>
</p>

Данные на 19 декабря 2026 г. Учтены коммиты в [основной ветке](https://github.com/rnsnwk-afk/bubble-drive-bot/commits/main/). Доли языков рассчитаны по объёму кода в GitHub Linguist.

<p align="center">
  <a href="https://rnsnwk-afk.github.io/bubble-drive-bot/#stats">Статистика на сайте</a> · <a href="https://github.com/rnsnwk-afk/bubble-drive-bot/activity">Активность</a> · <a href="https://github.com/rnsnwk-afk/bubble-drive-bot/actions">Сборки</a> · <a href="https://github.com/rnsnwk-afk/bubble-drive-bot/releases">Релизы</a>
</p>

</details>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/rnsnwk-afk/"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/chase-light.svg"><img src="docs/showcase/chase.svg" alt="Все проекты severom" width="100%"></picture></a>
</p>

<p align="center">
  <a href="https://github.com/rnsnwk-afk/bubble-drive-bot/discussions"><img src="docs/showcase/discuss.svg" alt="Обсудить" width="133"></a> &nbsp; <a href="https://github.com/rnsnwk-afk/bubble-drive-bot/releases/tag/showcase-2026.12"><img src="docs/showcase/assets.svg" alt="Оформление" width="161"></a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/rnsnwk-afk/">Портфолио</a> · <a href="https://github.com/rnsnwk-afk/bubble-drive-bot/releases">Релизы</a> · <a href="LICENSE">Лицензия</a> · <a href="docs/showcase/README.md">Об оформлении</a>
</p>

<p align="center">
  <a href="#top"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/footer-light.svg"><img src="docs/showcase/footer.svg" alt="Наверх" width="100%"></picture></a>
</p>
