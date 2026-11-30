const tg = window.Telegram?.WebApp;

const SIZE_NAMES = { compact: "Малое", regular: "Обычное", large: "Большое" };
const SIZE_SHORT = { compact: "S", regular: "M", large: "L" };

const state = { me: null, garage: null };

const $ = (selector) => document.querySelector(selector);

function el(tag, props = {}, ...children) {
    const node = document.createElement(tag);
    Object.assign(node, props);
    node.append(...children);
    return node;
}

function formatDuration(minutes) {
    if (minutes < 60) return `${minutes} мин`;
    const hours = Math.floor(minutes / 60);
    const rest = minutes % 60;
    return rest ? `${hours} ч ${rest} мин` : `${hours} ч`;
}

function formatTime(value) {
    return new Date(value).toLocaleString("ru-RU", {
        day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit",
    });
}

function minutesSince(value) {
    return Math.max(0, Math.floor((Date.now() - new Date(value).getTime()) / 60000));
}

function showNotice(text) {
    const notice = $("#notice");
    notice.textContent = text;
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
            "Authorization": `tma ${tg?.initData ?? ""}`,
            ...(body ? { "Content-Type": "application/json" } : {}),
        },
        body: body ? JSON.stringify(body) : undefined,
    });
    if (response.status === 204) return null;
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
        const message = data.error
            ?? data.errors?.map((item) => item.msg).join("; ")
            ?? "Что-то пошло не так";
        throw new Error(message);
    }
    return data;
}

function renderCounters() {
    const counters = $("#counters");
    counters.replaceChildren(
        ...Object.entries(SIZE_NAMES).map(([size, name]) =>
            el("div", { className: "counter" },
                el("b", { textContent: state.garage.free[size] ?? 0 }),
                el("span", { textContent: name.toLowerCase() }),
            ),
        ),
    );
}

function spotCaption(spot) {
    if (spot.is_free) return "свободно";
    if (spot.license_plate) return spot.license_plate;
    return "занято";
}

function renderGrid() {
    const spots = state.garage.spots;
    $("#grid-empty").hidden = spots.length > 0;
    $("#grid").replaceChildren(
        ...spots.map((spot) => {
            const classes = ["spot"];
            if (!spot.is_free) classes.push(spot.is_mine ? "mine" : "busy");
            const button = el("button", {
                className: classes.join(" "),
                type: "button",
                title: `Место ${spot.number}, ${SIZE_NAMES[spot.type].toLowerCase()}`,
            },
                el("b", { textContent: spot.number }),
                el("small", { textContent: SIZE_SHORT[spot.type] }),
                el("small", { textContent: spotCaption(spot) }),
            );
            button.addEventListener("click", () => onSpotClick(spot));
            return button;
        }),
    );
}

function renderMyCars() {
    const mine = state.garage.spots.filter((spot) => spot.is_mine);
    const container = $("#my-cars");
    if (mine.length === 0) {
        container.replaceChildren(el("p", { className: "muted empty", textContent: "Ваших машин на парковке нет." }));
        return;
    }
    container.replaceChildren(
        ...mine.map((spot) => {
            const leaveButton = el("button", { className: "button secondary", type: "button", textContent: "Забрать" });
            leaveButton.addEventListener("click", () => leave(spot.license_plate));
            return el("div", { className: "row" },
                el("div", {},
                    el("b", { textContent: spot.license_plate }),
                    el("span", {
                        className: "muted",
                        textContent: `Место ${spot.number} · стоит ${formatDuration(minutesSince(spot.started_at))}`,
                    }),
                ),
                leaveButton,
            );
        }),
    );
}

const SIZE_PLURAL = { compact: "малых", regular: "обычных", large: "больших" };

function renderSetup() {
    const isEmpty = state.garage.spots.length === 0;
    $("#setup").hidden = !isEmpty;
    $("#setup-button").hidden = !state.me.is_admin;
    $("#setup-text").textContent = state.me.is_admin
        ? "Создайте стандартную парковку одной кнопкой или добавьте места вручную во вкладке «Места»."
        : "Администратор ещё не добавил места. Загляните чуть позже.";
    $("#grid-empty").hidden = true;
    renderParkHint();
}

function renderParkHint() {
    const form = $("#park-form");
    const hint = $("#park-hint");
    const button = form.querySelector("button");
    if (state.garage.spots.length === 0) {
        button.disabled = true;
        hint.textContent = "Поставить машину пока нельзя: на парковке нет мест.";
        hint.hidden = false;
        return;
    }
    button.disabled = false;
    const size = new FormData(form).get("vehicle_size");
    const free = state.garage.free[size] ?? 0;
    hint.hidden = free > 0;
    hint.textContent = `Свободных ${SIZE_PLURAL[size]} мест нет — выберите другой размер или подождите.`;
}

async function loadGarage() {
    state.garage = await api("/api/garage");
    renderCounters();
    renderGrid();
    renderMyCars();
    renderSetup();
}

async function createDefaultSpots() {
    if (!(await confirmUser("Создать стандартную парковку на 12 мест?"))) return;
    try {
        const result = await api("/api/spots/default", { method: "POST" });
        haptic("success");
        await loadGarage();
        alertUser(result.created.length
            ? `Создано мест: ${result.created.length}.`
            : "Все 12 мест уже есть.");
    } catch (error) {
        haptic("error");
        alertUser(error.message);
    }
}

async function loadHistory() {
    const all = $("#history-all").checked;
    const items = await api(`/api/parkings/history${all ? "?all=true" : ""}`);
    const container = $("#history");
    if (items.length === 0) {
        container.replaceChildren(el("p", { className: "muted empty", textContent: "История пока пустая." }));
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
                    el("span", { className: "muted", textContent: `Место ${item.spot_number} · ${period}` }),
                ),
                el("b", { textContent: formatDuration(item.duration_minutes) }),
            );
        }),
    );
}

async function leave(licensePlate) {
    if (!(await confirmUser(`Забрать машину ${licensePlate}?`))) return;
    try {
        const parking = await api("/api/parkings/leave", { method: "POST", body: { license_plate: licensePlate } });
        haptic("success");
        alertUser(`Машина ${parking.license_plate} уехала. Простояла ${formatDuration(parking.duration_minutes)}.`);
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
        if (!(await confirmUser(`Удалить место ${spot.number}?`))) return;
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
        const minutes = formatDuration(minutesSince(spot.started_at));
        if (await confirmUser(`Место ${spot.number}: ${spot.license_plate}, стоит ${minutes}. Освободить место?`)) {
            await leave(spot.license_plate);
        }
        return;
    }
    const status = spot.is_free ? "свободно" : "занято";
    alertUser(`Место ${spot.number} (${SIZE_NAMES[spot.type].toLowerCase()}) — ${status}.`);
}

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
}

function setupHelp() {
    const help = $("#help");
    try {
        if (localStorage.getItem("help-closed") === "1") help.open = false;
    } catch {
        // Хранилище браузера может быть недоступно — тогда подсказка просто открыта.
    }
    help.addEventListener("toggle", () => {
        try {
            localStorage.setItem("help-closed", help.open ? "0" : "1");
        } catch {
            // Не критично: подсказка откроется снова при следующем запуске.
        }
    });
}

function setupForms() {
    $("#setup-button").addEventListener("click", createDefaultSpots);
    $("#default-spots-button").addEventListener("click", createDefaultSpots);
    document.querySelectorAll("#park-form [name=vehicle_size]").forEach((input) => {
        input.addEventListener("change", () => state.garage && renderParkHint());
    });

    $("#park-form").addEventListener("submit", async (event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const button = form.querySelector("button");
        const data = Object.fromEntries(new FormData(form));
        button.disabled = true;
        try {
            const parking = await api("/api/parkings", { method: "POST", body: data });
            haptic("success");
            form.reset();
            alertUser(`Машина ${parking.license_plate} стоит на месте ${parking.spot_number}.`);
            await loadGarage();
        } catch (error) {
            haptic("error");
            alertUser(error.message);
        } finally {
            button.disabled = false;
        }
    });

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
            alertUser(`Место ${data.number} добавлено.`);
        } catch (error) {
            haptic("error");
            alertUser(error.message);
        }
    });
}

async function start() {
    tg?.ready();
    tg?.expand();

    if (!tg?.initData) {
        $("#greeting").textContent = "";
        $(".tabs").hidden = true;
        $("#tab-parking").hidden = true;
        showNotice("Откройте приложение через бота @it_parking_bot в Telegram.");
        return;
    }

    setupTabs();
    setupHelp();
    setupForms();
    try {
        state.me = await api("/api/me");
        const hasName = /\p{L}/u.test(state.me.first_name);
        $("#greeting").textContent = hasName ? `Привет, ${state.me.first_name}!` : "Привет!";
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
