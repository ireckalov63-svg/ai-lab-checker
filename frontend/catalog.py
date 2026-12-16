import streamlit as st
from backend.catalog import create, archive, update_rules
from backend.rules import TYPES, HINTS
from hashlib import sha256
from pathlib import Path


def storage():
    if "sandbox" in st.session_state:
        return {"directory": Path(st.session_state.sandbox.name)}
    return {}
from frontend.components import e


def editor(texts, existing, prefix):
    rules = []
    for i, (text, old) in enumerate(zip(texts,existing),1):
        key = f"{prefix}_{i}_" + sha256(text.encode()).hexdigest()[:10]
        with st.expander(f"{i}. {text}"):
            kind = st.selectbox("Тип проверки", list(TYPES), format_func=TYPES.get,
                                index=list(TYPES).index(old.get("type","default")), key=key)
            item = {"type":kind}
            current = old if old.get("type") == kind else {}
            if kind in HINTS:
                label = "Название раздела" if kind=="section" else "Эталон критерия"
                item["expected"] = st.text_input(label, value=current.get("expected",""),
                    placeholder=HINTS[kind], key=key+kind, max_chars=400).strip()
            if kind == "number":
                st.caption("Список через ; или имя=число. Десятичная запятая и точка допустимы.")
                item["tolerance"] = st.number_input("Абсолютная погрешность", min_value=0.,
                    value=float(current.get("tolerance",0)), format="%.6f", key=key+"tol")
                item["ordered"] = st.checkbox("Учитывать порядок списка",current.get("ordered",False),key=key+"order")
                item["symbol"] = st.text_input("Если нет строки «Ответ», искать по обозначению",
                    current.get("symbol",""), placeholder="x для x₁, x₂",max_chars=20,key=key+"sym").strip()
            elif kind == "formula":
                st.caption("Разделяйте допустимые формулы знаком ;. Переменные однобуквенные. Пример P=U*I; P=U^2/R")
                item["minimum"] = st.number_input("Минимум разных формул",1,12,current.get("minimum",1),key=key+"min")
                item["substitution"] = st.checkbox("Нужна числовая подстановка",current.get("substitution",False),key=key+"sub")
            elif kind=="units":
                st.caption("Укажите величины и единицы через ;. Проверяется совместимость, без сравнения чисел.")
            elif kind=="code":
                st.caption("Для .py проверяется синтаксис, для .java — компиляция. Программа не запускается.")
            elif kind=="default":
                st.caption("Анализ кода для знакомых конструкций Python, остальные пункты оценивает ИИ.")
            rules.append(item)
    return rules


@st.dialog("Настройки проверки")
def configure(lab):
    st.text(lab.title)
    st.caption("Раскройте критерий и выберите способ проверки.")
    rules = editor([c.text for c in lab.criteria], [c.rule for c in lab.criteria], lab.id)
    if st.button("Сохранить настройки", type="primary", width="stretch"):
        try:
            update_rules(lab,rules)
        except (ValueError,OSError) as exc:
            st.error(str(exc))
        else:
            st.session_state.notice = "Настройки сохранены"
            st.rerun()


@st.dialog("Новая лабораторная", width="small")
def add_lab():
    with st.container():
        subject = st.text_input("Предмет", placeholder="Физика", max_chars=80)
        title = st.text_input("Название лабораторной", placeholder="Закон Ома", max_chars=120)
        task = st.text_area("Задание", height=78, max_chars=1800,
                            placeholder="Найти силу тока при U = 12 В и R = 6 Ом.")
        st.caption("Каждый критерий с новой строки. Всего до 12, хотя бы один обязательный.")
        required = st.text_area("Обязательные критерии", height=85,
                                placeholder="Записана формула I = U/R\nПолучен ответ 2 А")
        optional = st.text_area("Необязательные критерии", height=72,
                                placeholder="Сформулирован вывод")
        with st.expander("Эталон для проверки (по желанию)"):
            ref = st.text_area("Ожидаемый ответ и допустимые варианты", max_chars=1500, height=85)
        texts = [t.strip() for lines in (required, optional) for t in lines.splitlines() if t.strip()]
        rules = None
        if st.toggle("Настроить типы проверки", key="typed_new"):
            if not texts:
                st.caption("Введите критерии выше и нажмите Ctrl+Enter.")
            elif len(texts) <= 12:
                rules = editor(texts, [{} for _ in texts], "new")
        if st.button("Сохранить", type="primary", width="stretch"):
            try:
                lab = create(subject, title, task, required, optional, ref, rules=rules, **storage())
            except ValueError as exc:
                st.error(str(exc))
            except OSError:
                st.error("Не удалось записать файл. Проверьте права на папку rubrics.")
            else:
                st.session_state.pending_lab = lab.id
                st.session_state.notice = "Лабораторная добавлена"
                st.rerun()


@st.dialog("Удалить лабораторную?")
def delete_lab(lab):
    st.text(f"{lab.subject} — {lab.title}")
    st.write("Работа исчезнет из списка. Файл останется в архиве.")
    left, right = st.columns(2)
    if left.button("Отмена", width="stretch"):
        st.rerun()
    if right.button("Удалить", key="confirm_delete", type="primary", width="stretch"):
        try:
            archive(lab.id, **storage())
        except (OSError, ValueError):
            st.error("Не удалось убрать работу в архив. Обновите список и проверьте доступ к папке.")
        else:
            st.session_state.notice = "Лабораторная удалена"
            st.rerun()


def show_labs(loaded):
    if "notice" in st.session_state:
        st.toast(st.session_state.pop("notice"))
    with st.container(horizontal=True, vertical_alignment="center"):
        st.markdown('<div class="hero"><h1>Лабораторные</h1></div>', unsafe_allow_html=True)
        if st.button("+ Добавить", type="primary"):
            add_lab()
    st.markdown('<div class="hero"><p>Для готовности к сдаче нужно выполнить все обязательные критерии.</p></div>', unsafe_allow_html=True)
    if not loaded.rubrics:
        st.info("Добавьте первую лабораторную, чтобы начать проверку.")
    for i, lab in enumerate(loaded.rubrics):
        with st.container(key=f"labcard_{i}"):
            groups = ""
            for critical, name in [(True, "Обязательные"), (False, "Необязательные")]:
                items = "".join(f"""<li>{e(c.text)}<span class="tag">{e(TYPES[c.rule.get("type","default")])}</span></li>""" for c in lab.criteria if c.is_critical == critical)
                if items:
                    groups += f'<div class="group">{name}</div><ol>{items}</ol>'
            st.markdown(f'<div class="lab"><div class="subject">{e(lab.subject)}</div>'
                        f'<h3>{e(lab.title)}</h3><div class="d">{e(lab.task)}</div>'
                        f'{groups}</div>', unsafe_allow_html=True)
            with st.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center"):
                st.caption(", ".join(lab.allowed_formats))
                if st.button("Настроить", key=f"configure_{lab.id}", type="tertiary"):
                    configure(lab)
                if st.button("Удалить", key=f"remove_{lab.id}", type="tertiary"):
                    delete_lab(lab)
    for problem in loaded.problems:
        st.warning(problem)

