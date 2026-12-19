<p align="center">
  <picture>
    <source media="(max-width: 576px)" srcset="docs/readme/compact.svg">
    <img src="docs/readme/cover.svg" width="100%" alt="Bubble Drive — Файлы и папки в Telegram">
  </picture>
</p>

<p align="center">
  <a href="https://t.me/BubbleDriveBot"><img src="docs/readme/demo-sky.svg" alt="Демо" width="105"></a> &nbsp;
  <a href="#start"><img src="docs/readme/start.svg" alt="Запуск" width="112"></a>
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

[Портфолио severom](https://github.com/rnsnwk-afk) · [Лицензия](LICENSE)
