const tg = window.Telegram?.WebApp;

const SIZES = {
    compact: { name: "Малая", spot: "Малое", hint: "хэтчбек, мини", short: "S" },
    regular: { name: "Легковая", spot: "Легковое", hint: "седан, кроссовер", short: "M" },
    large: { name: "Большая", spot: "Большое", hint: "внедорожник, минивэн", short: "L" },
};

const PLATE_PATTERN = /^\d{4} [ABEIKMHOPCTX]{2}-[1-8]$/;
const CYRILLIC_TO_LATIN = { А: "A", В: "B", Е: "E", І: "I", К: "K", М: "M", Н: "H", О: "O", Р: "P", С: "C", Т: "T", Х: "X" };

const state = { me: null, garage: null, selectedSize: "regular", highlightSpot: null };

const $ = (selector) => document.querySelector(selector);

function el(tag, props = {}, ...children) {
    const node = document.createElement(tag);
    Object.assign(node, props);
    node.append(...children);
    return node;
}

function storage(key, value) {
    try {
        if (value === undefined) return localStorage.getItem(key);
        localStorage.setItem(key, value);
    } catch {
        // Хранилище может быть недоступно — это не мешает работе.
    }
    return null;
}

function formatDuration(minutes) {
    if (minutes < 1) return "меньше минуты";
    if (minutes < 60) return `${minutes} мин`;
    const hours = Math.floor(minutes / 60);
    const rest = minutes % 60;
    return rest ? `${hours} ч ${rest} мин` : `${hours} ч`;
}

function formatMoney(kopecks) {
    return `${(kopecks / 100).toFixed(2).replace(".", ",")} BYN`;
}

function formatTime(value) {
    return new Date(value).toLocaleString("ru-RU", {
        day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit",
    });
}

function minutesSince(value) {
    return Math.max(0, Math.floor((Date.now() - new Date(value).getTime()) / 60000));
}

function showNotice(text, kind = "") {
    const notice = $("#notice");
    notice.textContent = text;
    notice.className = `notice ${kind}`;
    notice.hidden = !text;
}

function alertUser(text) {
    if (tg?.showAlert) tg.showAlert(text);
    else window.alert(text);
}

function confirmUser(text) {
    return new Promise((resolve) => {
        if (tg?.showConfirm) tg.showConfirm(text, resolve);
        else resolve(window.confirm(text));
    });
}

function haptic(type) {
    tg?.HapticFeedback?.notificationOccurred(type);
}

async function api(path, { method = "GET", body } = {}) {
    const response = await fetch(path, {
        method,
        headers: {
            ...(tg?.initData ? { "Authorization": `tma ${tg.initData}` } : {}),
            ...(body ? { "Content-Type": "application/json" } : {}),
        },
        body: body ? JSON.stringify(body) : undefined,
    });
    if (response.status === 204) return null;
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
        throw new Error(data.error ?? data.errors?.map((item) => item.msg).join("; ") ?? "Что-то пошло не так");
    }
    return data;
}

/* ---------- Номер машины: маска 1234 AB-7 ---------- */

function formatPlate(raw) {
    const chars = [...raw.toUpperCase()].map((char) => CYRILLIC_TO_LATIN[char] ?? char);
    const digits = [];
    const letters = [];
    let region = "";
    for (const char of chars) {
        if (digits.length < 4) {
            if (/\d/.test(char)) digits.push(char);
        } else if (letters.length < 2) {
            if (/[ABEIKMHOPCTX]/.test(char)) letters.push(char);
        } else if (!region && /[1-8]/.test(char)) {
            region = char;
        }
    }
    let result = digits.join("");
    if (digits.length === 4 && (letters.length || raw.length > 4)) result += " ";
    result += letters.join("");
    if (letters.length === 2 && (region || /[-\s]$/.test(raw))) result += "-";
    return result + region;
}

function setupPlateInput() {
    const input = $("#plate");
    const hint = $("#plate-hint");
    const check = (showError) => {
        const valid = PLATE_PATTERN.test(input.value);
        input.classList.toggle("invalid", showError && !valid && input.value !== "");
        hint.textContent = showError && !valid && input.value
            ? "Формат: 4 цифры, 2 буквы, код региона — 1234 AB-7"
            : "Например: 1234 AB-7";
        return valid;
    };
    input.addEventListener("input", () => {
        input.value = formatPlate(input.value);
        check(false);
    });
    input.addEventListener("blur", () => check(true));
    return check;
}

/* ---------- Отрисовка ---------- */

function renderSizes() {
    const sizes = $("#sizes");
    sizes.replaceChildren(
        ...Object.entries(SIZES).map(([size, info]) => {
            const free = state.garage.free[size] ?? 0;
            const button = el("button", {
                type: "button",
                className: `size${size === state.selectedSize ? " selected" : ""}${free ? "" : " empty"}`,
            },
                el("b", { textContent: info.name }),
                el("small", { textContent: info.hint }),
                el("small", { className: "free", textContent: free ? `свободно: ${free}` : "мест нет" }),
            );
            button.addEventListener("click", () => {
                state.selectedSize = size;
                tg?.HapticFeedback?.selectionChanged();
                renderSizes();
            });
            return button;
        }),
    );
}

function renderMyCars() {
    const mine = state.garage.spots.filter((spot) => spot.is_mine);
    $("#my-cars").replaceChildren(
        ...mine.map((spot) => {
            const leaveButton = el("button", { className: "button big danger", type: "button", textContent: "Забрать машину" });
            leaveButton.addEventListener("click", () => leave(spot.license_plate));
            const showButton = el("button", { className: "link", type: "button", textContent: "Показать на схеме" });
            showButton.addEventListener("click", () => showOnScheme(spot.number));
            return el("div", { className: "card parked" },
                el("span", { className: "parked-label", textContent: "Ваша машина на месте" }),
                el("b", { className: "parked-number", textContent: `№${spot.number}` }),
                el("span", { className: "parked-plate", textContent: spot.license_plate }),
                el("span", {
                    className: "muted",
                    textContent: `${SIZES[spot.type].spot} место · стоит ${formatDuration(minutesSince(spot.started_at))}`,
                }),
                el("span", { className: "parked-cost", textContent: `К оплате сейчас: ${formatMoney(spot.cost)}` }),
                showButton,
                leaveButton,
            );
        }),
    );
    const hasCar = mine.length > 0;
    if (!hasCar) state.addAnother = false;
    $("#park-title").textContent = hasCar ? "Ещё одна машина" : "Поставить машину";
    $("#park-form").classList.toggle("secondary", hasCar);
    $("#add-another").hidden = !hasCar || state.addAnother;
    $("#park-form").hidden = state.garage.spots.length === 0 || (hasCar && !state.addAnother);

    // Последний номер подставляем, только если эта машина сейчас не на парковке.
    const plate = $("#plate");
    if (!plate.value) {
        const last = storage("last-plate");
        if (last && !mine.some((spot) => spot.license_plate === last)) plate.value = last;
    } else if (mine.some((spot) => spot.license_plate === plate.value)) {
        plate.value = "";
    }
}

function renderGrid() {
    $("#grid").replaceChildren(
        ...state.garage.spots.map((spot) => {
            const classes = ["spot"];
            if (!spot.is_free) classes.push(spot.is_mine ? "mine" : "busy");
            if (spot.number === state.highlightSpot) classes.push("pulse");
            const button = el("button", { className: classes.join(" "), type: "button" },
                el("b", { textContent: spot.number }),
                el("small", { textContent: SIZES[spot.type].short }),
                el("small", { textContent: spot.is_free ? "свободно" : spot.license_plate ?? "занято" }),
            );
            button.addEventListener("click", () => onSpotClick(spot));
            return button;
        }),
    );
}

function renderSetup() {
    const isEmpty = state.garage.spots.length === 0;
    $("#setup").hidden = !isEmpty;
    $("#setup-button").hidden = !state.me.is_admin;
    $("#setup-text").textContent = state.me.is_admin
        ? "Создайте стандартную парковку одной кнопкой или добавьте места вручную во вкладке «Места»."
        : "Администратор ещё не добавил места. Загляните чуть позже.";
    $("#scheme").hidden = isEmpty;
}

function render() {
    renderSetup();
    renderMyCars();
    renderSizes();
    renderGrid();
}

async function loadGarage() {
    state.garage = await api("/api/garage");
    render();
}

function showOnScheme(number) {
    state.highlightSpot = number;
    $("#scheme").open = true;
    renderGrid();
    $("#scheme").scrollIntoView({ behavior: "smooth", block: "start" });
}

/* ---------- Действия ---------- */

async function park(event, checkPlate) {
    event.preventDefault();
    const input = $("#plate");
    if (!checkPlate(true)) {
        input.focus();
        haptic("error");
        return;
    }
    const button = $("#park-button");
    button.disabled = true;
    try {
        const parking = await api("/api/parkings", {
            method: "POST",
            body: { license_plate: input.value, vehicle_size: state.selectedSize },
        });
        haptic("success");
        storage("last-plate", parking.license_plate);
        state.highlightSpot = parking.spot_number;
        state.addAnother = false;
        input.value = "";
        showNotice("");
        await loadGarage();
        window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (error) {
        haptic("error");
        alertUser(error.message);
    } finally {
        button.disabled = false;
    }
}

async function leave(licensePlate) {
    if (!(await confirmUser(`Забрать машину ${licensePlate}?`))) return;
    try {
        const parking = await api("/api/parkings/leave", { method: "POST", body: { license_plate: licensePlate } });
        haptic("success");
        state.highlightSpot = null;
        showNotice(`Машина ${parking.license_plate} уехала с места №${parking.spot_number}. ` +
            `Простояла ${formatDuration(parking.duration_minutes)}. К оплате: ${formatMoney(parking.cost)}.`, "success");
        await loadGarage();
    } catch (error) {
        haptic("error");
        alertUser(error.message);
    }
}

async function onSpotClick(spot) {
    if (spot.is_mine) {
        await leave(spot.license_plate);
        return;
    }
    if (state.me.is_admin && spot.is_free) {
        if (!(await confirmUser(`Удалить место №${spot.number}?`))) return;
        try {
            await api(`/api/spots/${spot.number}`, { method: "DELETE" });
            haptic("success");
            await loadGarage();
        } catch (error) {
            haptic("error");
            alertUser(error.message);
        }
        return;
    }
    if (state.me.is_admin && !spot.is_free) {
        if (await confirmUser(`Место №${spot.number}: ${spot.license_plate}, стоит ${formatDuration(minutesSince(spot.started_at))}. Освободить?`)) {
            await leave(spot.license_plate);
        }
        return;
    }
    alertUser(`${SIZES[spot.type].spot} место №${spot.number} — ${spot.is_free ? "свободно" : "занято"}.`);
}

async function createDefaultSpots() {
    if (!(await confirmUser("Создать стандартную парковку на 12 мест?"))) return;
    try {
        const result = await api("/api/spots/default", { method: "POST" });
        haptic("success");
        await loadGarage();
        alertUser(result.created.length ? `Создано мест: ${result.created.length}.` : "Все 12 мест уже есть.");
    } catch (error) {
        haptic("error");
        alertUser(error.message);
    }
}

async function loadHistory() {
    const params = new URLSearchParams();
    if ($("#history-all").checked) params.set("all", "true");
    const plate = $("#history-search").value.trim();
    if (plate) params.set("plate", plate);
    const query = params.toString();
    const items = await api(`/api/parkings/history${query ? `?${query}` : ""}`);
    const container = $("#history");
    if (items.length === 0) {
        const text = plate ? "Ничего не найдено." : "Вы ещё не ставили машину.";
        container.replaceChildren(el("p", { className: "muted empty", textContent: text }));
        return;
    }
    container.replaceChildren(
        ...items.map((item) => {
            const period = item.is_active
                ? `с ${formatTime(item.started_at)} · стоит сейчас`
                : `${formatTime(item.started_at)} — ${formatTime(item.ended_at)}`;
            return el("div", { className: "row" },
                el("div", {},
                    el("b", { textContent: item.license_plate }),
                    el("span", { className: "muted", textContent: `Место №${item.spot_number} · ${period}` }),
                ),
                el("div", { className: "row-total" },
                    el("b", { textContent: formatMoney(item.cost) }),
                    el("span", { className: "muted", textContent: formatDuration(item.duration_minutes) }),
                ),
            );
        }),
    );
}

/* ---------- Запуск ---------- */

function setupTabs() {
    document.querySelectorAll(".tab").forEach((tab) => {
        tab.addEventListener("click", () => {
            document.querySelectorAll(".tab").forEach((item) => item.classList.toggle("active", item === tab));
            for (const name of ["parking", "history", "admin"]) {
                $(`#tab-${name}`).hidden = name !== tab.dataset.tab;
            }
            tg?.HapticFeedback?.selectionChanged();
            if (tab.dataset.tab === "history") loadHistory().catch((error) => alertUser(error.message));
        });
    });
    $("#history-all").addEventListener("change", () => loadHistory().catch((error) => alertUser(error.message)));

    // Ищем не на каждую букву, а когда пользователь на 0,3 секунды перестал печатать.
    let searchTimer;
    $("#history-search").addEventListener("input", () => {
        clearTimeout(searchTimer);
        searchTimer = setTimeout(() => loadHistory().catch((error) => alertUser(error.message)), 300);
    });
}

function setupForms() {
    const checkPlate = setupPlateInput();
    $("#park-form").addEventListener("submit", (event) => park(event, checkPlate));
    $("#add-another").addEventListener("click", () => {
        state.addAnother = true;
        renderMyCars();
        $("#plate").focus();
    });
    $("#setup-button").addEventListener("click", createDefaultSpots);
    $("#default-spots-button").addEventListener("click", createDefaultSpots);
    $("#spot-form").addEventListener("submit", async (event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const data = Object.fromEntries(new FormData(form));
        data.number = Number(data.number);
        try {
            await api("/api/spots", { method: "POST", body: data });
            haptic("success");
            form.reset();
            await loadGarage();
            alertUser(`Место №${data.number} добавлено.`);
        } catch (error) {
            haptic("error");
            alertUser(error.message);
        }
    });
}

async function start() {
    tg?.ready();
    tg?.expand();

    // В Telegram входим по его подписи, в браузере — по аккаунту на сайте.
    const inTelegram = Boolean(tg?.initData);
    try {
        state.me = await api("/api/me");
    } catch (error) {
        if (!inTelegram) {
            window.location.href = "/login";
            return;
        }
        showNotice(error.message);
        return;
    }
    $("#logout-form").hidden = inTelegram;

    setupTabs();
    setupForms();
    try {
        $("#admin-badge").hidden = !state.me.is_admin;
        $("#admin-tab").hidden = !state.me.is_admin;
        $("#history-all-switch").hidden = !state.me.is_admin;
        await loadGarage();
        setInterval(() => loadGarage().catch(() => {}), 30000);
    } catch (error) {
        showNotice(error.message);
    }
}

start();
