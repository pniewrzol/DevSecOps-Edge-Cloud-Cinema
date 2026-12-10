const shows = document.querySelector("#shows");
const availability = document.querySelector("#availability");
const booking = document.querySelector("#booking");
const reserve = document.querySelector("#reserve");
const result = document.querySelector("#result");
const resultMessage = document.querySelector("#result-message");
const code = document.querySelector("#code");
const codeValue = code.querySelector("strong");
const seats = [...document.querySelectorAll(".seat")];
const selection = new Set();
let occupied = new Set();
let activeShow;
let ready = false;
let submitting = false;
let loadSequence = 0;

async function api(path, options) {
  const response = await fetch(path, options);
  return { status: response.status, data: await response.json() };
}

function showAvailability(message, state = "info") {
  availability.textContent = message;
  availability.dataset.state = state;
  availability.hidden = !message;
}

function showResult(message = "", state = "info", reservationCode = "") {
  result.dataset.state = state;
  resultMessage.textContent = message;
  codeValue.textContent = reservationCode;
  code.hidden = !reservationCode;
  result.hidden = !message;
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
  showResult("Sprawdzamy dostępność miejsc…");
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
    showResult();
  } catch {
    if (sequence !== loadSequence) return;
    showResult("Nie udało się pobrać planu miejsc. Wybierz seans ponownie.", "warning");
  }
  renderSeats();
}

async function loadRepertoire() {
  showAvailability("Pobieramy repertuar…");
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
      showAvailability(
        data.shows.length
          ? "Wyświetlamy ostatni zapisany repertuar. Rezerwacje są chwilowo niedostępne."
          : "Brak zapisanego repertuaru. Rezerwacje są chwilowo niedostępne.",
        "warning",
      );
    } else if (data.shows.length) {
      showAvailability("");
      selectShow(data.shows[0], shows.firstElementChild);
    } else {
      showAvailability("Brak dostępnych seansów.");
    }
  } catch {
    showAvailability("Nie udało się pobrać repertuaru. Odśwież stronę, aby spróbować ponownie.", "warning");
  }
}

for (const seat of seats) {
  seat.addEventListener("click", () => {
    const id = seat.dataset.seat;
    if (!selection.delete(id)) selection.add(id);
    showResult();
    renderSeats();
  });
}

reserve.addEventListener("click", async () => {
  if (!ready || submitting || !selection.size) return;
  submitting = true;
  showResult("Zapisujemy rezerwację…");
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
      showResult(
        `Rezerwacja potwierdzona. Miejsca: ${data.seats.join(", ")}. Podaj kod przy kasie.`,
        "success",
        data.code,
      );
    } else if (status === 409) {
      occupied = new Set(data.occupied);
      const conflicts = [...selection].filter(seat => occupied.has(seat));
      for (const seat of conflicts) selection.delete(seat);
      showResult(
        `Zajęte miejsca: ${conflicts.join(", ")}. Rezerwacja nie została zapisana. Sprawdź wybór i spróbuj ponownie.`,
        "warning",
      );
    } else if (status === 400) {
      showResult("Sprawdź wybór miejsc i spróbuj ponownie.", "warning");
    } else {
      throw new Error();
    }
  } catch {
    ready = false;
    showResult(
      "Nie udało się potwierdzić rezerwacji. Wybierz seans ponownie, aby sprawdzić dostępność miejsc.",
      "warning",
    );
  } finally {
    submitting = false;
    renderSeats();
  }
});

loadRepertoire();
