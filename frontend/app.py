"""Интерфейс ИИ-ассистента проверки лабораторных работ (Streamlit).
Вся логика проверки — в пакете backend/; здесь только экраны."""
import threading
import time
from pathlib import PurePosixPath

import streamlit as st
from frontend.catalog import show_labs

from backend import config, llm
from backend.code_checks import java_available
from backend.pipeline import Progress, run_check
from backend.readers import supported_extensions
from backend.rubrics import load_rubrics
from frontend import components as ui
from frontend.styles import CSS

st.set_page_config(page_title="Проверка лабораторных", page_icon="✅", layout="centered")
st.markdown(CSS, unsafe_allow_html=True)

S = st.session_state
cloud = globals().get("cloud", False)
if cloud and "sandbox" not in S:
    import tempfile
    import shutil
    from pathlib import Path
    from backend.rubrics import RUBRICS_DIR
    folder = tempfile.TemporaryDirectory(prefix="lab_session_")
    for item in RUBRICS_DIR.glob("*.json"):
        shutil.copyfile(item, Path(folder.name) / item.name)
    S.sandbox = folder
S.setdefault("page", "check")        # check | labs
S.setdefault("screen", "upload")     # upload | processing | result | error
S.setdefault("upload_key", 0)
S.setdefault("rubric_id", None)


@st.fragment(run_every=5)
def status_bar():
    st.markdown(ui.topbar(llm.server_status(), config.MODEL), unsafe_allow_html=True)


def go(screen: str):
    S.screen = screen


def reset():
    S.screen = "upload"
    S.upload_key += 1
    S.pop("job", None)
    S.pop("payload", None)


# ---------- шапка ----------
if cloud:
    from frontend.browser_ollama import bridge, BrowserClient
    bar = st.empty()
    status = bridge(key="ollama_probe", data={"status":S.get("local_status","checking")},
                    default={"status":"checking"}, on_status_change=lambda: None).status
    S.local_status = status if status in ("ready","checking","blocked","offline","no_model") else "offline"
    bar.markdown(ui.topbar(S.local_status, "qwen2.5:7b"), unsafe_allow_html=True)
    if S.local_status != "ready":
        with st.expander("Как подключить Ollama на этом компьютере"):
            st.markdown("Запустите Ollama и установите модель командой `ollama pull qwen2.5:7b`. "
                        "В Windows выполните [setup-ollama.cmd](https://github.com/ireckalov63-svg/ai-lab-checker/blob/main/setup-ollama.cmd) "
                        "один раз. Разрешите браузеру доступ к локальной сети для этого сайта. "
                        "Если доступ заблокирован, измените разрешения сайта и обновите страницу.")
            st.caption("Без подключения работают только автоматические пункты. Скрипт разрешает этому сайту доступ к API Ollama.")
    st.caption("Модель работает на вашем ПК. Файл и ответ обрабатываются также в Streamlit Cloud. Не загружайте личные данные.")
else:
    status_bar()
with st.container(key="nav"):
    c1, c2, _ = st.columns([1, 1, 4])
    for col, page, label in ((c1, "check", "Проверка"), (c2, "labs", "Лабораторные")):
        with col:
            key = f"nav_on_{page}" if S.page == page else f"nav_{page}"
            if st.button(label, key=key, type="tertiary"):
                S.page = page
                st.rerun()

loaded = load_rubrics(S.sandbox.name) if cloud else load_rubrics()   # перечитывается при каждом обновлении страницы
rubrics = {r.id: r for r in loaded.rubrics}


# ---------- страница «Лабораторные» ----------
if S.page == "labs":
    show_labs(loaded)
    st.stop()

if S.get("payload") and S.payload["rubric_id"] not in rubrics:
    reset()

if "pending_lab" in S:
    S.rubric_id = S.pop("pending_lab")
    reset()


# ---------- экран 1: загрузка ----------
def screen_upload():
    st.markdown('<div class="hero"><h1>Проверьте свою лабораторную работу</h1>'
                '<p>Загрузите выполненную работу и получите подробную обратную связь по критериям преподавателя.</p></div>',
                unsafe_allow_html=True)
    if not rubrics:
        st.info("Откройте вкладку «Лабораторные» и добавьте задание.")
        for p in loaded.problems:
            st.caption(p)
        return

    st.markdown('<div class="label">Лабораторная работа</div>', unsafe_allow_html=True)
    ids = list(rubrics)
    if S.rubric_id not in ids:
        S.rubric_id = ids[0]
    chosen = st.selectbox("Лабораторная работа", ids, key="rubric_id",
                          format_func=lambda i: f"{rubrics[i].subject} — {rubrics[i].title}", label_visibility="collapsed")
    r = rubrics[chosen]
    st.markdown(f'<div class="rubric-meta">{ui.e(r.task)} · критериев: {len(r.criteria)}</div>', unsafe_allow_html=True)

    st.markdown('<div class="label">Файл с работой</div>', unsafe_allow_html=True)
    exts = [x for x in supported_extensions() if x in r.allowed_formats or x == ".zip"]
    up = st.file_uploader("Файл с работой", type=[x.lstrip(".") for x in exts],
                          key=f"up_{chosen}_{S.upload_key}", label_visibility="collapsed")
    allowed = [x for x in r.allowed_formats if x in exts]
    hint = "Для этой работы: " + ", ".join(allowed) + (". Один файл или ZIP с одним файлом. До 5 МБ и 20 000 символов." if ".zip" in exts else ". До 5 МБ и 20 000 символов.")
    st.markdown(f'<div class="hint">{ui.e(hint)}</div>', unsafe_allow_html=True)

    with st.expander("Или вставьте текст работы"):
        typed = st.text_area("Текст работы", key=f"text_{chosen}_{S.upload_key}", max_chars=20000,
                             disabled=up is not None, placeholder="Вставьте отчёт или ответ…")
    if up is not None:
        ext = PurePosixPath(up.name).suffix.lower()
        with st.container(key="file_row"):
            a, b = st.columns([6, 1.3])
            a.markdown(ui.file_card(up.name, ext, up.size), unsafe_allow_html=True)
            if b.button("Удалить", key="rm"):
                S.upload_key += 1
                st.rerun()

    with st.container(key="go"):
        if st.button("Проверить работу", type="primary", disabled=up is None and not typed.strip(), key="start"):
            S.payload = {"name": up.name if up else "Ответ.txt",
                         "data": up.getvalue() if up else typed.encode(), "rubric_id": chosen}
            go("processing")
            st.rerun()
    if up is None and not typed.strip():
        st.markdown('<div class="hint">Кнопка станет доступна после выбора файла или ввода текста.</div>', unsafe_allow_html=True)
    if loaded.problems:
        st.markdown(f'<div class="hint">Не загружено лабораторных: {len(loaded.problems)}. См. вкладку «Лабораторные».</div>', unsafe_allow_html=True)


# ---------- экран 2: процесс ----------
def screen_processing():
    p = S.get("payload")
    if not p or p["rubric_id"] not in rubrics:
        reset(); st.rerun()
    rubric = rubrics[p["rubric_id"]]
    ext = PurePosixPath(p["name"]).suffix.lower()
    st.markdown(f'<div class="hero"><h1>Идёт проверка</h1><p>{ui.e(p["name"])} · {ui.e(rubric.title)}</p></div>',
                unsafe_allow_html=True)

    skip = None
    if ext not in (".py", ".java", ".zip"):
        skip = "Не применяется к этому формату"
    elif ext == ".java" and not java_available():
        skip = "Компиляция недоступна: JDK не найден"

    if "active" not in p:
        p["active"] = Progress()
        p["client"] = BrowserClient() if cloud and S.local_status == "ready" else None
        threading.Thread(target=run_check, args=(p["name"], p["data"], rubric, p["active"]),
                         kwargs={"cloud":cloud, "client":p["client"]}, daemon=True).start()
    progress = p["active"]
    slot = st.empty()
    while not progress.finished:
        slot.markdown(ui.steps(progress.stage, progress.queue_position, skip, int(time.time() - progress.started)),
                      unsafe_allow_html=True)
        if p["client"] and p["client"].step():
            if st.button("Отменить проверку"):
                reset()
                st.rerun()
            return
        time.sleep(0.2)
    p.pop("client", None)
    p.pop("active", None)
    S.job = progress
    go("error" if progress.error else "result")
    st.rerun()


# ---------- экран 3: результат ----------
def screen_result():
    job = S.job
    res, meta = job.result, job.meta
    st.markdown('<div class="result">', unsafe_allow_html=True)
    st.markdown(ui.verdict_block(res), unsafe_allow_html=True)
    st.markdown('<div class="section-title">Критерии</div>', unsafe_allow_html=True)
    st.markdown(ui.criteria_list(res), unsafe_allow_html=True)
    st.markdown('<div class="section-title">Рекомендации</div>', unsafe_allow_html=True)
    st.markdown(ui.recommendations(res), unsafe_allow_html=True)
    st.markdown('<div class="section-title">О проверке</div>', unsafe_allow_html=True)
    st.markdown(ui.meta_block(meta, res), unsafe_allow_html=True)
    st.markdown('</div>', unsafe_allow_html=True)
    st.markdown("<div style='height:24px'></div>", unsafe_allow_html=True)
    with st.container(key="actions"):
        a, b, _ = st.columns([2, 2, 3])
        if a.button("Проверить другую работу", type="primary", key="again"):
            reset(); st.rerun()
        if b.button("Проверить ещё раз", key="redo"):
            go("processing"); st.rerun()


# ---------- экран 4: ошибки ----------
def screen_error():
    err = S.job.error
    html, retry = ui.error_block(err.kind)
    st.markdown(f'<div class="hero"><h1>Проверка не выполнена</h1></div>', unsafe_allow_html=True)
    st.markdown(html, unsafe_allow_html=True)
    st.markdown("<div style='height:20px'></div>", unsafe_allow_html=True)
    with st.container(key="actions"):
        a, b, _ = st.columns([2, 2, 3])
        if retry and a.button("Повторить попытку", type="primary", key="retry"):
            go("processing"); st.rerun()
        if b.button("Загрузить другой файл", key="other", type="secondary" if retry else "primary"):
            reset(); st.rerun()


{"upload": screen_upload, "processing": screen_processing,
 "result": screen_result, "error": screen_error}[S.screen]()
