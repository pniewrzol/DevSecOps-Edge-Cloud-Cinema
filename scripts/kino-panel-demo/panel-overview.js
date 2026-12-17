(() => {
  const overviewTime = document.querySelector('#overview-time');
  const outcome = document.querySelector('#overview-result');
  const refresh = document.querySelector('#refresh-overview');
  const showSelect = document.querySelector('#show-select');
  const loadSeats = document.querySelector('#load-seats');
  const seatsNotice = document.querySelector('#seat-notice');
  const seatPlans = document.querySelector('#seat-plans');
  const releaseStatus = document.querySelector('#release-status');
  const releaseData = document.querySelector('#release-data');
  const inventory = document.querySelector('#inventory-data');
  const readinessCards = [...document.querySelectorAll('#readiness-summary .check')];
  const refreshAfter = 60_000;
  const roles = [['cloud', 'Cloud'], ['edge', 'Edge']];
  const repository = document.querySelector('#actions-link').href.replace(/\/actions\/workflows\/[^/]+$/, '');
  const date = new Intl.DateTimeFormat('pl-PL', { dateStyle: 'short', timeStyle: 'medium' });
  const plural = new Intl.PluralRules('pl-PL');
  let snapshot;
  let snapshotCurrent = false;
  let nextRead = 0;
  let readinessId;
  let loading = false;
  let actionRunning = false;
  let generation = 0;
  let pendingRead = false;
  let lastState;
  let lastOperation;
  let lastRunning;
  let statusUnavailable = false;

  function element(tag, value = '', className = '') {
    const node = document.createElement(tag);
    node.textContent = value;
    if (className) node.className = className;
    return node;
  }

  function link(label, href) {
    const node = element('a', label, 'history-link');
    node.href = href;
    node.target = '_blank';
    node.rel = 'noopener noreferrer';
    return node;
  }

  function dateText(value) {
    const time = Date.parse(value);
    return Number.isFinite(time) && new Date(time).getUTCFullYear() > 1970 ? date.format(time) : '—';
  }

  function duration(seconds) {
    if (!Number.isFinite(seconds)) return '—';
    const days = Math.floor(seconds / 86400);
    const hours = Math.floor(seconds / 3600) % 24;
    return [days && `${days} d`, (days || hours) && `${hours} godz.`, `${Math.floor(seconds / 60) % 60} min`]
      .filter(Boolean).join(' ');
  }

  function facts(pairs) {
    const list = element('dl', '', 'facts');
    for (const [name, value] of pairs) {
      const field = element('dd');
      field.append(value instanceof Node ? value : String(value ?? '—'));
      list.append(element('dt', name), field);
    }
    return list;
  }

  function card(title) {
    const item = element('article', '', 'node-data');
    item.append(element('h3', title));
    return item;
  }

  function http(probe) {
    return probe?.status ? `HTTP ${probe.status}` : 'Brak odpowiedzi';
  }

  function repertoireText(probe, isEdge) {
    const list = probe?.data?.shows;
    if (probe?.status !== 200 || !Array.isArray(list)) return http(probe);
    const online = probe.data.online === true;
    const source = isEdge && !online ? ' · pamięć kiosku, offline' : '';
    const word = { one: 'seans', few: 'seanse', many: 'seansów' }[plural.select(list.length)] ?? 'seansu';
    return `${http(probe)} · ${list.length} ${word}${source}`;
  }

  function jsonDetails(label, probe) {
    const detail = element('details');
    detail.append(element('summary', label));
    detail.append(element('pre', probe?.data == null
      ? (probe?.error || 'Brak odpowiedzi do wyświetlenia.')
      : JSON.stringify(probe.data, null, 2)));
    return detail;
  }

  function renderApi(nodes) {
    for (const [role] of roles) {
      const api = nodes[role].api;
      const root = document.querySelector(`#probes-${role}`);
      root.replaceChildren(facts([
        ['/health', http(api.health)],
        ['/api/repertoire', repertoireText(api.repertoire, role === 'edge')],
      ]));
      if (nodes[role].errors?.length) root.append(element('p', nodes[role].errors.join(' · '), 'notice probe-error'));
      const roleUrl = document.querySelector(`#${role}-link`).href;
      const links = element('div', '', 'api-links');
      links.append(link('Otwórz /health', new URL('/health', roleUrl)),
        link('Otwórz repertuar', new URL('/api/repertoire', roleUrl)));
      root.append(links, jsonDetails('JSON · health', api.health), jsonDetails('JSON · repertuar', api.repertoire));
      document.querySelector(`[data-api-status="${role}"]`).textContent =
        `Health: ${http(api.health)} · Repertuar: ${repertoireText(api.repertoire, role === 'edge')}`;
    }
    const edge = nodes.edge.api.repertoire;
    const connection = edge?.data?.online;
    const badge = document.querySelector('[data-api-status="wg"]');
    badge.textContent = edge?.status === 200 && typeof connection === 'boolean'
      ? `Łączność kiosku z Cloud: ${connection ? 'online' : 'offline'}`
      : 'Łączność kiosku z Cloud: brak odczytu';
  }

  function renderRelease(data) {
    const bothRunning = roles.every(([role]) => data.nodes[role].app?.state === 'running');
    const status = bothRunning
      ? (data.same_release === true ? 'Zgodny obraz i wydanie na obu VM'
        : data.same_release === false ? 'Różne wydania lub obrazy' : 'Brak danych do porównania')
      : 'Brak dwóch uruchomionych aplikacji do porównania';
    releaseStatus.textContent = status;
    releaseStatus.dataset.state = bothRunning && data.same_release === true ? 'ok' : 'warning';
    releaseData.hidden = false;
    releaseData.replaceChildren(...roles.map(([role, label]) => {
      const app = data.nodes[role].app;
      const item = card(label);
      const revision = app?.revision;
      const release = app?.release;
      const run = /^(\d+)-(\d+)$/.exec(release ?? '');
      const sha = /^[a-f0-9]{40}$/.test(revision ?? '');
      item.append(facts([
        ['Commit', sha ? link(revision.slice(0, 7), `${repository}/commit/${revision}`) : revision],
        ['Wydanie', run ? link(release, `${repository}/actions/runs/${run[1]}/attempts/${run[2]}`) : release],
      ]));
      return item;
    }));
  }

  function showContainer(container) {
    const states = { running: 'Uruchomiony', exited: 'Zatrzymany', created: 'Utworzony', restarting: 'Restartuje się' };
    const health = container.health === 'none' ? '' : ` · ${container.health}`;
    return (states[container.state] ?? container.state) + health;
  }

  function renderInventory(data) {
    const runner = card('Runner');
    runner.append(facts([
      ['Host', data.runner.hostname], ['System', data.runner.system],
      ['Czas pracy', duration(data.runner.uptime_seconds)], ['Panel', 'Odpowiada'],
    ]));
    inventory.replaceChildren(runner);
    for (const [role, label] of roles) {
      const node = data.nodes[role];
      const item = card(label);
      if (node.host) {
        item.append(facts([
          ['Host', node.host.hostname], ['System', node.host.system],
          ['Czas pracy', duration(node.host.uptime_seconds)], ['SSH', 'Odczyt potwierdzony'],
        ]));
      } else {
        item.append(element('p', 'Brak odczytu SSH.', 'notice probe-error'));
      }
      if (node.app) {
        const app = node.app;
        const container = element('details');
        container.append(element('summary', app.name), facts([
          ['Stan', showContainer(app)], ['Restarty', app.restarts], ['Start', dateText(app.started)],
          ['Obraz', app.image], ['ID obrazu', app.image_id],
        ]));
        item.append(container);
      }
      if (Object.keys(node.services).length) {
        const serviceNames = { postgres: 'PostgreSQL', prometheus: 'Prometheus', grafana: 'Grafana',
          'ai-exporter': 'Eksporter AI', blackbox: 'Blackbox' };
        item.append(facts(Object.entries(node.services).map(([name, value]) => [
          serviceNames[name] ?? name, value ? showContainer(value) : 'Nie znaleziono',
        ])));
      }
      inventory.append(item);
    }
    const tunnel = card('WireGuard');
    const peers = { reachable: 'Cloud odpowiada', 'no-reply': 'Brak odpowiedzi ICMP', unknown: 'Brak pomiaru' };
    tunnel.append(facts([
      ['Tunel Edge', data.wireguard.detail],
      ['Ping po tunelu', peers[data.wireguard.peer] ?? peers.unknown],
      ['Odczyt', dateText(data.wireguard.checked_at ?? data.checked_at)],
    ]));
    inventory.append(tunnel);
  }

  function showOptions(data) {
    const old = showSelect.value;
    const shows = new Map();
    for (const [role] of roles) {
      const list = data.nodes[role].api.repertoire?.data?.shows;
      if (!Array.isArray(list)) continue;
      for (const show of list) {
        if (show && typeof show.title === 'string' && typeof show.id === 'string'
            && /^[a-z0-9][a-z0-9-]{0,31}$/.test(show.id)) {
          shows.set(show.id, show);
        }
      }
    }
    showSelect.replaceChildren(new Option(
      shows.size ? 'Wybierz seans' : 'Brak seansów w odczytanym repertuarze', '',
    ));
    for (const show of shows.values()) showSelect.add(new Option(`${show.time ?? ''} · ${show.title}`, show.id));
    if (shows.has(old)) showSelect.value = old;
  }

  function renderSeats(data) {
    const selected = showSelect.value;
    seatPlans.hidden = !selected || selected !== data.show;
    if (seatPlans.hidden) {
      seatPlans.replaceChildren();
      seatsNotice.textContent = selected ? 'Kliknij „Sprawdź miejsca”, żeby odczytać ten seans.' : '';
      return;
    }
    seatsNotice.textContent = 'Fiolet oznacza miejsce zajęte. Stan na moment odczytu.';
    seatPlans.replaceChildren(...roles.map(([role, label]) => {
      const item = card(label);
      const probe = data.nodes[role].api.seats;
      if (probe?.status !== 200 || !Array.isArray(probe.data?.occupied)) {
        item.append(element('p', `Nie udało się odczytać miejsc · ${http(probe)}`, 'notice probe-error'),
          jsonDetails('JSON · plan sali', probe));
        return item;
      }
      const occupied = new Set(probe.data.occupied.filter(seat => /^[A-F](?:[1-9]|1[0-4])$/.test(seat)));
      const grid = element('div', '', 'seats');
      for (const row of 'ABCDEF') {
        for (let number = 1; number <= 14; number++) {
          const id = row + number;
          const taken = occupied.has(id);
          const seat = element('span', id, taken ? 'seat occupied' : 'seat');
          seat.title = `${id} · ${taken ? 'zajęte' : 'wolne'}`;
          seat.setAttribute('aria-label', seat.title);
          grid.append(seat);
        }
      }
      const scroll = element('div', '', 'seat-scroll');
      scroll.append(grid);
      item.append(element('p', `${occupied.size} zajętych · ${84 - occupied.size} wolnych`, 'reading'),
        scroll, jsonDetails('JSON · plan sali', probe));
      return item;
    }));
  }

  function showReading(card, result, status, detail) {
    card.dataset.result = result;
    card.querySelector('span').textContent = status;
    if (detail !== undefined) card.querySelector('p').textContent = detail;
  }

  function renderReadiness(data) {
    const [app, demo, agent] = readinessCards;
    const { application, demo: demoReady, checks, monitoring_issues: missing } = data.readiness;
    const appProblems = [
      ['cloud', 'Cloud /health'], ['cloud-repertoire', 'repertuar Cloud'],
      ['edge', 'Edge /health'], ['repertoire', 'dostęp kiosku do repertuaru Cloud'], ['wg', 'WireGuard'],
    ].filter(([key]) => !checks[key]).map(([, label]) => label);
    const demoProblems = [
      !application && 'gotowość aplikacji',
      !checks.release && 'zgodność wydań',
      missing.length && `monitoring (${missing.join(', ')})`,
    ].filter(Boolean);
    showReading(app, application ? 'ok' : 'error', application ? 'Gotowa' : 'Wymaga uwagi',
      application ? 'Cloud, kiosk i połączenie z API działają.' : `Sprawdź: ${appProblems.join(', ')}.`);
    showReading(demo, demoReady ? 'ok' : 'error', demoReady ? 'Gotowe' : 'Wymaga uwagi',
      demoReady ? 'Wydania są zgodne, a kontenery monitoringu działają.' : `Sprawdź: ${demoProblems.join(', ')}.`);
    const probe = data.nodes.cloud.portainer_agent;
    showReading(agent, probe ? (probe.reachable ? 'ok' : 'error') : 'pending',
      probe ? (probe.reachable ? 'Osiągalny' : 'Brak połączenia') : 'Brak odczytu',
      probe ? `Portainer · TCP ${probe.address}` : 'Portainer · test połączenia TCP');
  }

  function render(data) {
    snapshot = data;
    snapshotCurrent = true;
    nextRead = performance.now() + refreshAfter;
    outcome.textContent = '';
    overviewTime.textContent = `Ostatni odczyt: ${dateText(data.checked_at)}`;
    renderReadiness(data);
    renderApi(data.nodes);
    renderRelease(data);
    renderInventory(data);
    showOptions(data);
    renderSeats(data);
  }

  function updateButtons() {
    refresh.disabled = loading || actionRunning;
    showSelect.disabled = !snapshotCurrent || loading || actionRunning || showSelect.options.length < 2;
    loadSeats.disabled = !snapshotCurrent || loading || actionRunning || !showSelect.value;
  }

  function invalidate(message) {
    generation += 1;
    snapshotCurrent = false;
    overviewTime.textContent = snapshot
      ? `${message} Poprzedni odczyt: ${dateText(snapshot.checked_at)}.` : message;
    outcome.textContent = '';
    const details = ['Cloud, kiosk i połączenie z API', 'Aplikacja, wydania i monitoring', 'Portainer · test połączenia TCP'];
    readinessCards.forEach((card, index) => showReading(card, 'pending', 'Oczekiwanie na odczyt', details[index]));
    releaseStatus.dataset.state = 'warning';
    releaseStatus.textContent = 'Zgodność wydań oczekuje na aktualny odczyt.';
    for (const badge of document.querySelectorAll('[data-api-status]')) {
      badge.textContent = 'Oczekiwanie na aktualny odczyt.';
    }
    for (const root of document.querySelectorAll('#probes-cloud, #probes-edge, #inventory-data')) {
      root.replaceChildren(element('p', 'Oczekiwanie na aktualny odczyt.', 'reading'));
    }
    releaseData.hidden = true;
    seatPlans.hidden = true;
    seatsNotice.textContent = '';
  }

  function requestRead() {
    pendingRead = true;
    if (!loading && !actionRunning) {
      pendingRead = false;
      load(showSelect.value);
    }
  }

  async function load(show) {
    if (loading || actionRunning) return;
    loading = true;
    nextRead = performance.now() + refreshAfter;
    const requestedGeneration = generation;
    updateButtons();
    overviewTime.textContent = 'Pobieram aktualny stan środowiska…';
    try {
      const url = new URL('/overview', location.origin);
      if (show) url.searchParams.set('show', show);
      const response = await fetch(url, { headers, cache: 'no-store' });
      if (!response.ok) throw new Error('Nie udało się pobrać stanu środowiska.');
      const data = await response.json();
      if (requestedGeneration === generation && !actionRunning) render(data);
    } catch (error) {
      if (requestedGeneration === generation) invalidate(error.message);
    } finally {
      loading = false;
      updateButtons();
      if (pendingRead) requestRead();
    }
  }

  window.cinemaOverview = {
    operationStarted() {
      actionRunning = true;
      invalidate('Trwa operacja. Dane API mogą się zmienić.');
      updateButtons();
    },
    unavailable() {
      if (statusUnavailable) return;
      statusUnavailable = true;
      invalidate('Brak bieżącego odczytu statusów.');
      updateButtons();
    },
    sync(states, job) {
      const signature = JSON.stringify(Object.values(states).map(state => [state.state, state.image]));
      const changed = lastState !== undefined && lastState !== signature;
      const completed = !job.running && job.id && (lastRunning || (lastState !== undefined && job.id !== lastOperation));
      const started = job.running && (!lastRunning || job.id !== lastOperation);
      const reconnected = statusUnavailable;
      lastState = signature;
      lastOperation = job.id;
      lastRunning = job.running;
      statusUnavailable = false;
      actionRunning = job.running;
      if (started || changed || completed || reconnected) {
        invalidate(job.running ? 'Trwa operacja. Dane API mogą się zmienić.'
          : 'Stan środowiska się zmienił. Odświeżam dane.');
        if (!job.running) {
          if (completed && job.overview && job.id !== readinessId) {
            readinessId = job.id;
            render(job.overview);
            outcome.textContent = `${dateText(job.overview.checked_at)} · ${job.message}`;
            outcome.dataset.state = job.outcome;
            pendingRead = false;
          } else {
            requestRead();
          }
        }
      } else if (!loading && !job.running && performance.now() >= nextRead) {
        invalidate('Odświeżam stan gotowości.');
        requestRead();
      }
      updateButtons();
    },
  };

  refresh.addEventListener('click', () => load(showSelect.value));
  loadSeats.addEventListener('click', () => load(showSelect.value));
  showSelect.addEventListener('change', () => {
    if (snapshotCurrent) renderSeats(snapshot);
    updateButtons();
  });
  load();
})();
