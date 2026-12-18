# Panel demonstracyjny Kina Edge–Cloud

Panel działa na VM Runner i wysyła istniejącym połączeniem SSH polecenia do VM Cloud i Edge. Przyciski sterują tylko kontenerami aplikacji kina oraz usługą WireGuard na Edge. Statusy są odświeżane co kilka sekund. Na Runnerze potrzebne są Python 3.10+, klient OpenSSH i systemd.

## 1. Jednorazowe przygotowanie

- Użyj na Runnerze konta, które ma działający klucz SSH do obu VM. Domyślne ścieżki to `~/.ssh/cinema-deploy` i `~/.ssh/known_hosts`. W `known_hosts` muszą być zweryfikowane odciski obu maszyn. Na obu VM konto musi mieć dostęp do Dockera i zapisu w `/opt/cinema/.deploy.lock`.
- Na **Edge** otwórz `sudo visudo -f /etc/sudoers.d/cinema-demo`. Dla użytkownika `user` wpisz jedną regułę, o ile tego uprawnienia jeszcze nie ma. Jeśli konto ma inną nazwę, podstaw ją zamiast `user`.

  ```sudoers
  user ALL=(root) NOPASSWD: /usr/bin/systemctl start wg-quick@wg0.service, /usr/bin/systemctl stop wg-quick@wg0.service
  ```

- Na **Cloud** włącz działanie usług użytkownika po zakończeniu sesji SSH. Dzięki temu awaryjny timer będzie mógł przywrócić Cloud, nawet jeśli Runner się rozłączy.

  ```bash
  sudo loginctl enable-linger user
  ```

## 2. Autostart na Runnerze

Na **Runnerze** skopiuj pliki panelu z katalogu głównego pobranego repozytorium i uruchom instalator. Przykład używa katalogu `~/projekty/kino-panel-demo`.

```bash
mkdir -p ~/projekty/kino-panel-demo
cp -a scripts/kino-panel-demo/. ~/projekty/kino-panel-demo/
bash ~/projekty/kino-panel-demo/install-service.sh
```

Instalator tworzy dowiązanie `~/kino-panel-demo` do rzeczywistego katalogu, jeśli jest potrzebne, i uruchamia usługę. Jeśli wcześniej uruchomiłeś panel w terminalu, zakończ tę instancję przez `Ctrl+C`, żeby zwolnić port 8765. Kod `200/CHDIR` oznacza, że systemd nie mógł wejść do katalogu wskazanego przez usługę.

`enable-linger` pozwala uruchomić usługę przy starcie Runnera i utrzymuje ją po wylogowaniu. Na **Cloud** to ustawienie ma osobny cel i jest potrzebne timerowi awaryjnemu próby anomalii.

Stan i logi usługi na Runnerze:

```bash
systemctl --user status kino-panel-demo.service --no-pager
journalctl --user -u kino-panel-demo.service -n 40 --no-pager
```

Jeśli używasz innych adresów lub ścieżek do klucza, wpisz ustawienia w `~/.config/kino-panel-demo/panel.env`. Przykład:

```dotenv
CINEMA_CLOUD_SSH_TARGET=user@10.77.20.10
CINEMA_EDGE_SSH_TARGET=user@10.77.10.10
CINEMA_DEMO_SSH_KEY=/home/user/.ssh/cinema-deploy
CINEMA_DEMO_KNOWN_HOSTS=/home/user/.ssh/known_hosts
CINEMA_DEMO_GRAFANA_URL=http://127.0.0.1:3000/d/cinema-devsecops-m4/cinema-devsecops
CINEMA_DEMO_PROMETHEUS_URL=http://127.0.0.1:9090/
CINEMA_DEMO_PORTAINER_URL=https://10.77.20.10:9443/
CINEMA_DEMO_CLOUD_URL=http://10.77.20.10:5000/
CINEMA_DEMO_EDGE_URL=http://10.77.10.10:5001/
CINEMA_DEMO_EDGE_GUARD_IP=10.77.10.10
CINEMA_DEMO_CLOUD_WG_IP=10.77.100.2
CINEMA_DEMO_EDGE_AGENT_IP=10.77.10.10
```

Domyślnie panel odczytuje te pliki SSH z katalogu domowego i łączy się z adresami powyżej. Po zmianie konfiguracji wykonaj `systemctl --user restart kino-panel-demo.service`. Do szybkiego testu możesz też w katalogu panelu użyć `python3 panel.py`, gdy usługa jest zatrzymana.

## Dostęp z laptopa

Panel słucha tylko lokalnie na Runnerze na porcie `8765`. Grafana i Prometheus słuchają lokalnie na Cloud. Do wszystkich trzech usług prowadzą dwa połączenia SSH.

Jeśli logujesz się hasłem, uruchom polecenia w dwóch terminalach i zostaw je otwarte. Użyj swoich adresów i nazwy konta, jeśli różnią się od przykładu.

```bash
ssh -N -o ExitOnForwardFailure=yes \
  -L 127.0.0.1:3000:127.0.0.1:3000 \
  -L 127.0.0.1:9090:127.0.0.1:9090 user@10.77.20.10
```

```bash
ssh -N -o ExitOnForwardFailure=yes \
  -L 127.0.0.1:8765:127.0.0.1:8765 user@10.77.60.10
```

Otwórz [panel Runnera](http://127.0.0.1:8765), [Grafanę](http://127.0.0.1:3000) albo [Prometheusa](http://127.0.0.1:9090). SSH zapewnia dostęp do panelu, a panel sprawdza adres żądania i token strony przed wykonaniem akcji. Konta z dostępem lokalnym do Runnera mają dostęp do panelu.

### Oba tunele z jednego skryptu

Opcjonalnie utwórz na laptopie osobny klucz. Gdy plik klucza już istnieje, użyj go i pomiń generowanie. Polecenia `ssh-copy-id` dopisują klucz laptopa do konta na obu VM i zachowują klucze używane przez Runnera.

```bash
ssh-keygen -t ed25519 -f ~/.ssh/kino-demo -C kino-demo-laptop
ssh-copy-id -i ~/.ssh/kino-demo.pub user@10.77.20.10
ssh-copy-id -i ~/.ssh/kino-demo.pub user@10.77.60.10
```

Zapisz poniższy skrypt np. w `~/.local/bin/kino-tunele`. Nadaj mu uprawnienie do uruchomienia poleceniem `chmod +x ~/.local/bin/kino-tunele`. Możesz dodać skrót na pulpicie wskazujący pełną ścieżkę do skryptu i ustawić uruchamianie w terminalu. Po `Ctrl+C` skrypt zamknie oba połączenia.

```bash
#!/usr/bin/env bash
key="$HOME/.ssh/kino-demo"
if [[ ${1:-} == --agent ]]; then
  ssh-add "$key" || exit 1
elif ! ssh-add -T "$key.pub" >/dev/null 2>&1; then
  exec ssh-agent "$0" --agent
fi

options=(-N -i "$key" -o IdentitiesOnly=yes -o BatchMode=yes -o ExitOnForwardFailure=yes)
ssh "${options[@]}" \
  -L 127.0.0.1:3000:127.0.0.1:3000 \
  -L 127.0.0.1:9090:127.0.0.1:9090 user@10.77.20.10 &
cloud_pid=$!
ssh "${options[@]}" \
  -L 127.0.0.1:8765:127.0.0.1:8765 user@10.77.60.10 &
runner_pid=$!
trap 'kill "$cloud_pid" "$runner_pid" 2>/dev/null || true' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
wait -n "$cloud_pid" "$runner_pid"
```

Jeśli na laptopie mapujesz Grafanę na inny port, wpisz adres widoczny z przeglądarki do `CINEMA_DEMO_GRAFANA_URL` na Runnerze i zrestartuj usługę panelu. Dla Prometheusa ustaw odpowiednio `CINEMA_DEMO_PROMETHEUS_URL`.

Adresy skrótów do kina i kiosku ustaw na adresy używane przez przeglądarkę, np. domeny obsługiwane przez Caddy. Zmiana tych skrótów nie zmienia celu SSH.

Skrót Portainera otwiera serwer na Cloud. **Cloud → agent Edge** sprawdza z hosta Cloud, czy można otworzyć połączenie TCP z agentem pod adresem LAN Edge przez CHR. Domyślny adres to `10.77.10.10:9001`. Zmień IP przez `CINEMA_DEMO_EDGE_AGENT_IP`, jeśli agent działa pod innym adresem. Status opisuje osiągalność portu. Logowanie i listę środowisk sprawdzisz w Portainerze.

## Podgląd i sprawdzenie gotowości

- **Gotowość aplikacji** uwzględnia `/health` i repertuar obu aplikacji, włączony WireGuard oraz `online: true` na Edge. Repertuar z pamięci kiosku jest widoczny także offline, a stan gotowości sygnalizuje wtedy brak połączenia.
- **Gotowość do pokazu** uwzględnia stan aplikacji, zgodność wydań i stan kontenerów Prometheusa, Grafany, eksportera AI oraz Blackbox. Agent Portainera ma własny wskaźnik. **Sprawdź gotowość** odświeża te dane i zapisuje wynik w historii.
- **Podgląd API** pokazuje status HTTP i rozwijany JSON. Runner odpytuje aplikacje przez SSH i lokalne połączenie w kontenerze. Gdy kiosk korzysta z pamięci, można zobaczyć repertuar mimo `online: false`.
- **Plan sali** pokazuje odczyt wolnych i zajętych miejsc dla wybranego seansu z Cloud i Edge. Jeśli odczyt miejsc nie działa, panel pokazuje kod odpowiedzi. Odczyt nie tworzy rezerwacji.
- **Wydania Cloud i Edge** pokazują porównanie obrazów, commit i odnośnik do przebiegu Actions. W **Maszyny i kontenery** są dane hosta, stan i czas startu kontenera, liczba restartów oraz stan usług monitoringu na Cloud. Przycisk **Odśwież dane** wykonuje kolejny odczyt.
- Panel odświeża gotowość po zmianie stanu usług, na żądanie i mniej więcej co minutę. Podczas operacji lub gdy odczyt się nie uda, panel oznacza dane jako oczekujące na aktualizację.
- Stan interfejsu WireGuard wynika z flagi `UP` na `wg0`. Osobny ping z Edge pokazuje, czy Cloud odpowiada przez tunel, jeśli na Edge jest dostępne polecenie `ping`. Ustaw `CINEMA_DEMO_CLOUD_WG_IP` na adres Cloud w tunelu, a `CINEMA_DEMO_EDGE_GUARD_IP` na adres administracyjny przypisany do VM Edge. Dostęp kiosku do API jest sprawdzany przez repertuar.

## 3. Próba anomalii

1. Zacznij przy zdrowych aplikacjach Cloud i Edge oraz włączonym WireGuardzie. Wybierz moment, kiedy nikt nie rezerwuje miejsc.
2. Kliknij **Rozpocznij próbę**. Panel najpierw sprawdza repertuar kiosku, żeby zapisać go w pamięci. Następnie ustawia awaryjny timer na Cloud, zatrzymuje aplikację na około 65 sekund i przez maksymalnie 45 sekund odpytuje plan miejsc dla pierwszego dostępnego seansu z repertuaru. Kiosk powinien zwrócić błędy 503. Prometheus nadal może czytać metryki Edge.
3. Panel pokazuje bieżący etap próby i wyłącza przyciski do zakończenia operacji. Po próbie czeka na stan `healthy` Cloud i odpytuje kiosk o repertuar, aby potwierdzić odzyskanie połączenia. W Grafanie sprawdź alert, a przy włączonym OpenRouterze także czas ostatniego opisu dla Edge. Detekcja zależy od próbek zebranych przez Prometheusa. OpenRouter ma limit jednej próby na węzeł na 15 minut.

Próba używa tej samej blokady co GitHub Actions podczas wdrażania na Cloud. Przy przerwaniu sesji zadziała lokalny timer awaryjny ustawiony przed zatrzymaniem aplikacji. Jeśli Cloud nadal nie działa, w jego konsoli sprawdź `docker ps -a` i uruchom ręcznie `docker start cinema-cloud-app-1`. Stan WireGuarda można przywrócić z konsoli Edge przez `sudo systemctl start wg-quick@wg0.service`.

## 4. Przywracanie dema i test odmowy

- **Przywróć demo** pokazuje osobno stan Cloud, WireGuarda, kiosku Edge i dostępu kiosku do repertuaru. Uruchamia elementy, które są zatrzymane, i potwierdza `online: true` w odpowiedzi kiosku. Jeśli któryś etap się nie powiedzie, panel wskazuje etap i udostępnia komunikat w sekcji **Szczegóły techniczne**.
- **Sprawdź odmowę 401** wysyła z kontenera Cloud jedno żądanie do lokalnego `/metrics` bez tokenu. Wynik `401` potwierdza działanie ochrony. Grafana pokaże zmianę licznika przy kolejnym odczycie metryk, zwykle po kilkunastu sekundach. Sprawdź kafelek „Odmowy 401 /metrics (5m)”. Odczyty repertuaru i planu podczas prób również korzystają z lokalnego adresu wewnątrz kontenera, więc nie zależą od adresów LAN VM.

## 5. Historia operacji

Panel zapisuje start, koniec, wynik i krótkie podsumowanie każdej uruchomionej akcji oraz końcowy odczyt stanu Cloud, Edge i WireGuarda. W sekcji **Historia operacji** zobaczysz 25 ostatnich wpisów. **Pobierz CSV** zapisuje pełną historię z czasem UTC. Surowe komunikaty SSH, tokeny i kody rezerwacji są poza historią.

Baza SQLite jest w `~/.local/state/kino-panel-demo/history.sqlite3`, więc wpisy zachowują się po restarcie i podmianie plików panelu. Kolumna podsumowania wypełnia się przy nowych operacjach. Możesz zmienić ścieżkę przez `CINEMA_DEMO_HISTORY_FILE` w konfiguracji usługi. Jeśli proces panelu zakończy się podczas operacji, kolejny start oznaczy taki wpis jako **Przerwana**. Statusy trzech usług pozwalają wtedy sprawdzić, jaki jest bieżący stan dema.

Link **Pokaż w Grafanie** otwiera dashboard od minuty przed startem do dwóch minut po zakończeniu operacji. Dla trwającej operacji zakres kończy się w bieżącym momencie. Jeśli wpis nie ma godziny zakończenia, link pokazuje dwie minuty po starcie.

## 6. Aktualizacja działającej usługi

Pobierz aktualne pliki z repozytorium. Po zakończeniu bieżącej próby skopiuj je do katalogu używanego przez usługę. Jeśli to `~/projekty/kino-panel-demo`, uruchom z katalogu głównego repozytorium na Runnerze:

```bash
cp -a scripts/kino-panel-demo/. ~/projekty/kino-panel-demo/
systemctl --user restart kino-panel-demo.service
systemctl --user status kino-panel-demo.service --no-pager
```

Odśwież panel przez dotychczasowy tunel SSH.
