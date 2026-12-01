const shows = document.querySelector("#shows");
const availability = document.querySelector("#availability");
const booking = document.querySelector("#booking");
const reserve = document.querySelector("#reserve");
const result = document.querySelector("#result");
const code = document.querySelector("#code");
const seats = [...document.querySelectorAll(".seat")];
const selection = new Set();
const unavailable = "Rezerwacja jest chwilowo niedostępna.";
let occupied = new Set();
let activeShow;
let ready = false;
let submitting = false;
let loadSequence = 0;

async function api(path, options) {
  const response = await fetch(path, options);
  return { status: response.status, data: await response.json() };
}

function showNotice(message) {
  availability.textContent = message;
  availability.hidden = !message;
}

function renderSeats() {
  for (const seat of seats) {
    const id = seat.dataset.seat;
    const taken = occupied.has(id);
    seat.classList.toggle("taken", taken);
    seat.disabled = taken || !ready || submitting;
    seat.setAttribute("aria-label", `Miejsce ${id}${taken ? ", zajęte" : ""}`);
    seat.setAttribute("aria-pressed", selection.has(id));
  }
  document.querySelector("#selection").textContent = selection.size
    ? `Wybrane miejsca: ${[...selection].join(", ")}` : "Nie wybrano miejsc.";
  reserve.disabled = !selection.size || !ready || submitting;
  for (const button of shows.querySelectorAll("button")) button.disabled = submitting;
}

async function selectShow(show, button) {
  if (submitting) return;
  const sequence = ++loadSequence;
  activeShow = show;
  ready = false;
  booking.hidden = false;
  code.hidden = true;
  result.textContent = "Sprawdzamy dostępność miejsc…";
  selection.clear();
  occupied.clear();
  for (const item of shows.querySelectorAll("button")) {
    item.setAttribute("aria-pressed", item === button);
  }
  document.querySelector("#movie").textContent = show.title;
  document.querySelector("#show-detail").textContent = `${show.time} · ${show.hall}`;
  renderSeats();
  try {
    const { status, data } = await api(`/api/showings/${show.id}/seats`);
    if (sequence !== loadSequence) return;
    if (status !== 200) throw new Error();
    occupied = new Set(data.occupied);
    ready = true;
    result.textContent = "";
  } catch {
    if (sequence !== loadSequence) return;
    result.textContent = unavailable;
  }
  renderSeats();
}

async function loadRepertoire() {
  try {
    const { status, data } = await api("/api/repertoire");
    if (status !== 200) throw new Error();
    for (const show of data.shows) {
      const button = document.createElement("button");
      button.className = "show";
      button.type = "button";
      button.setAttribute("aria-pressed", "false");
      for (const [tag, className, value] of [
        ["span", "time", show.time],
        ["strong", "", show.title],
        ["span", "meta", `${show.genre} · ${show.duration} · ${show.hall}`],
      ]) {
        const item = document.createElement(tag);
        item.className = className;
        item.textContent = value;
        button.append(item);
      }
      button.addEventListener("click", () => selectShow(show, button));
      button.disabled = !data.online;
      shows.append(button);
    }
    if (!data.online) {
      showNotice(data.shows.length ? `Ostatnio zapisany repertuar. ${unavailable}`
        : `Brak zapisanego repertuaru. ${unavailable}`);
    } else if (data.shows.length) {
      selectShow(data.shows[0], shows.firstElementChild);
    }
  } catch {
    showNotice("Nie można pobrać repertuaru. Odśwież stronę, aby spróbować ponownie.");
  }
}

for (const seat of seats) {
  seat.addEventListener("click", () => {
    const id = seat.dataset.seat;
    if (!selection.delete(id)) selection.add(id);
    code.hidden = true;
    result.textContent = "";
    renderSeats();
  });
}

reserve.addEventListener("click", async () => {
  if (!ready || submitting || !selection.size) return;
  submitting = true;
  result.textContent = "Zapisujemy rezerwację…";
  code.hidden = true;
  renderSeats();
  try {
    const { status, data } = await api(`/api/showings/${activeShow.id}/reservations`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ seats: [...selection] }),
    });
    if (status === 201) {
      for (const seat of data.seats) occupied.add(seat);
      selection.clear();
      result.textContent = `Zarezerwowano ${data.seats.join(", ")}. Podaj ten kod przy kasie.`;
      code.textContent = data.code;
      code.hidden = false;
    } else if (status === 409) {
      occupied = new Set(data.occupied);
      for (const seat of occupied) selection.delete(seat);
      result.textContent = "Ktoś właśnie zajął co najmniej jedno z wybranych miejsc. Sprawdź zaktualizowany plan.";
    } else if (status === 400) {
      result.textContent = data.error;
    } else {
      throw new Error();
    }
  } catch {
    ready = false;
    result.textContent = "Brak potwierdzenia zapisu. Sprawdź ponownie dostępność miejsc, wybierając seans.";
  } finally {
    submitting = false;
    renderSeats();
  }
});

loadRepertoire();
