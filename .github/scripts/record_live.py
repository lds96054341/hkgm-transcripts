#!/usr/bin/env python3
"""★19 한경 글로벌마켓 라이브를 방송 중에 녹음해 음성 받아쓰기로 남긴다.

월스트리트나우(월나우)는 방송이 끝나면 채널 멤버십 전용으로 바뀌어(2026-09-30 확인)
방송 뒤에 도는 수집기로는 자막도 오디오도 받을 수 없다. 방송 중에는 공개라서,
라이브가 시작되면 yt-dlp --live-from-start 로 오디오를 처음부터 받아 두고
방송이 끝나면 Whisper 로 받아쓴다.

결과는 수집기와 같은 형식으로 transcripts/<id>.enc 에 암호화해 두고,
색인 항목은 _out/live/<id>.json 에 남긴다. 커밋은 워크플로의 Commit 단계가
최신 main 위에서 하고, index.json 반영은 merge_live_index.py 가 한다.

환경변수
  YT_COOKIES, TRANSCRIPT_KEY  수집기와 같은 시크릿
  VIDEO_ID                    이 영상만 기다려 녹음(수동 실행용). 없으면 채널에서 찾는다.
  POLL_UNTIL_KST              라이브를 찾는 마감(HH:MM). 비우면 ★27 market_clock 의 deadline(EDT 08:00 / EST 09:00). VIDEO_ID 가 있으면 시작 후 90분.
  TITLE_FILTER                제목 정규식(비우면 월나우만: WALLNOW_PAT). VIDEO_ID 가 있으면 쓰지 않는다.
  CAPTION_WAIT_MIN            ★23 녹음이 실패했을 때 유튜브 자막을 기다리는 시간(분, 기본 60)
  RETRY_ATTEMPT               ★25 몇 번째 러너인지(첫 실행 1). 녹음이 실패하면 다음 러너로 넘긴다.
  GH_TOKEN, GH_REPO           ★25 다음 러너를 띄울 때 쓴다(gh workflow run)
결과는 _out/result.txt 에 한 줄로 남긴다(recorded / caption / no_live / skipped / failed: …).

★23 녹음 실패 시 자막 대체
  녹음을 못 했거나(라이브를 놓침·녹음 오류·포함률 부족·받아쓰기 빈 결과) 하면, 방송이 끝난 직후
  멤버십 전용으로 바뀌기 전에 유튜브 자막(자동 자막 포함)을 몇 분 간격으로 받아 본다.
  받으면 수집기와 같은 30초 블록으로 저장하고 색인에 source=caption, caption_fallback=true 로 남긴다.
  멤버십 전용 오류가 나면 더 기다려도 받을 수 없으므로 바로 끝낸다.

★25 녹음 재시도·다른 러너로 넘기기 (2026-10-29)
  10/29 에는 라이브를 찾고도 4가지 방식이 2분 안에 모두 실패(빈 파일·봇 확인)하고 바로 자막 대체로 넘어가
  아무것도 받지 못했다. 코드·도구·쿠키는 성공한 10/28 과 같았으니 유튜브가 그 러너 IP 를 막은 것으로 본다.
  그래서 같은 러너에서 REC_RETRY_MIN 분 동안 REC_RETRY_GAP 초 간격으로 방식 묶음을 되풀이하고,
  그래도 안 되고 방송이 아직 중이면 새 러너(다른 IP)로 record-live 를 다시 실행해 넘긴다(최대 MAX_RUNNERS 대).
  마지막 러너만 자막 대체를 한다. --live-from-start 라 늦게 붙은 러너도 처음부터 받는다.

★26 월나우만 녹음·마감 09:00 (2026-11-05)
  11/1 미국 서머타임 해제 뒤 06:30 무렵 「박신영의 클로징벨 요것만」 라이브가 새로 생기고
  월나우는 07:00~08:30 으로 늦어졌다. 예전에는 처음 발견한 라이브를 녹음하고 07:40 까지만 기다려서
  11/3·11/5 에 클로징벨을 잘못 녹음하고 월나우를 놓쳤다. 이제 제목이 월나우인 라이브만 녹음한다.

★29 봇 차단 구분 (2026-11-14)
  11/13·11/14 에는 유튜브 봇 차단으로 영상 상태가 전부 NA 로 와서 '라이브 없음'으로 끝났고,
  수집기 경고가 이를 '월나우 방송 없음'으로 잘못 보였다. 라이브를 찾는 동안 상태를 읽은 비율이
  절반 미만이면 '월나우 확인 불가(봇 차단)'로 실패 처리한다(실행이 빨간색, ::error:: 로 남는다).

★31 영어 번역 제목 (2026-11-17)
  유튜브가 계정·IP 에 따라 제목을 영어로 자동 번역해 줄 때가 있다. 월나우는 "Kim Hyun-seok's Wall Now" 가 되므로
  제목 필터에 영어 표기도 넣는다(yt-dlp youtube:lang=ko 는 목록 API 가 403 으로 끊겨 쓰지 않는다).

★30 집 노트북 우선 (2026-11-15)
  GitHub 러너 IP 는 음성 다운로드가 봇 차단되기 쉬워 집 노트북(self-hosted, RUNNER_KIND=home)에서 먼저 녹음한다.
  GitHub 러너(RUNNER_KIND=github)는 보험이다. 라이브를 찾으면 오늘 노트북 녹음 실행이 '진행 중'인지 보고,
  진행 중이면 방송이 이어지는 동안 기다렸다가 노트북이 성공하면 물러난다(yielded). 노트북 실행이 없거나
  (꺼져서 대기만 하는 실행은 진행 중이 아님) 실패로 끝나면 직접 녹음한다. --live-from-start 라 늦게 시작해도 처음부터 받는다.

★27 서머타임 자동 인식 (2026-11-05)
  마감·자막 대체 마감을 고정하지 않고 market_clock.py 가 뉴욕 서머타임 여부로 계산한다
  (EDT: 08:00·08:30, EST: 09:00·09:30 KST). 3월 서머타임 시작·11월 해제 때 손댈 필요가 없다.

★32 마감 뒤 늦게 뜬 예약 실행은 건너뜀 (2026-12-17)
  12/15~16 에 GitHub 예약 실행이 저녁·밤에 뒤늦게 떠서, 라이브 찾기 마감(EST 09:00 / EDT 08:00 KST,
  CLOCK['deadline'])을 지난 채 한 번 조회하고 '월나우 확인 불가' failed 로 끝나 실패 메일이 갔다.
  이제 실행 시작 시각이 이미 마감을 지났으면 YouTube 를 조회하지 않고 _out/result.txt 에 skipped 를
  남긴 뒤 정상 종료한다(워크플로의 실패 조건 grep '^failed' 에 걸리지 않는다).
  VIDEO_ID 를 지정한 수동 실행과 정상 시간대 실행, 실제 녹음 실패(★25)는 그대로 다룬다.
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
CHANNEL = {"key": "hkgm", "name": "한경 글로벌마켓", "id": "UCWskYkV4c4S9D__rsfOl2JA"}
CLIENTS = ["default", "tv", "web_safari", "mweb"]
TMP, STAGE = "_live_tmp", "_out"
POLL_SEC = 90
REC_TIMEOUT = 130 * 60        # 녹음 한 번의 최대 시간(월나우는 40분 안팎)
MIN_COVERAGE = 0.5            # 받은 오디오가 방송 길이의 절반도 안 되면 버린다
WHISPER_MODEL = "small"
CAPTION_POLL_SEC = 180         # ★23 자막 대체: 확인 간격
# ★23 자막 대체: 이 시각(KST)이 지나면 한 번만 확인 — ★27 서머타임에 따라 08:30(EDT)/09:30(EST)
REC_RETRY_MIN = 12             # ★25 같은 러너에서 녹음을 되풀이하는 시간(분)
REC_RETRY_GAP = 60             # ★25 방식 묶음 사이 쉬는 시간(초)
MAX_RUNNERS = 3                # ★25 첫 러너 포함 최대 몇 대까지 넘기나
ATTEMPT = int(os.environ.get("RETRY_ATTEMPT") or 1)
MEMBERS = re.compile(r"members|Join this channel|멤버십", re.I)
KNOWN_STATUS = {"is_live", "is_upcoming", "was_live", "not_live", "post_live"}
PROBES = {"total": 0, "known": 0}    # ★29 라이브 찾기 중 상태 조회 건수 / 상태를 읽은 건수
WALLNOW_PAT = r"(?i)월나우|월스트리트\s?나우|Wall\s?Now|Wall\s?Street\s?Now"   # ★31 영어 번역 제목(Kim Hyun-seok's Wall Now) 포함   # ★26 녹음 대상(TITLE_FILTER 기본값)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import market_clock                                    # ★27 서머타임에 따른 시간표
CLOCK = market_clock.schedule()
DOMAIN_PROMPT = (
    "미국 증시와 반도체 시장 브리핑입니다. "
    "엔비디아, 삼성전자, SK하이닉스, 마이크론, 브로드컴, TSMC, 인텔, AMD, "
    "HBM, 파운드리, 오픈AI, 앤트로픽, 팔란티어, 테슬라, 애플, 알파벳, "
    "연준, FOMC, 파월, 워시 의장, 국채금리, 나스닥, S&P500, 다우, 코스피, "
    "환율, 관세, 희토류, CATL, BYD 등이 언급됩니다."
)

os.makedirs(os.path.join(STAGE, "live"), exist_ok=True)


def result(msg):
    open(os.path.join(STAGE, "result.txt"), "w", encoding="utf-8").write(msg + "\n")
    print("[결과] " + msg)


KEY = os.environ.get("TRANSCRIPT_KEY", "").strip()
if not KEY:
    result("failed: TRANSCRIPT_KEY 시크릿이 없음")
    raise SystemExit(1)

base = []
if os.environ.get("YT_COOKIES", "").strip():
    with open("cookies.txt", "w") as f:
        f.write(os.environ["YT_COOKIES"])
    base += ["--cookies", "cookies.txt"]
base += ["--sleep-requests", "1.5"]


class _Fail:
    def __init__(self, msg):
        self.returncode, self.stdout, self.stderr = 1, "", msg


def run(args, timeout=300):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return _Fail(f"타임아웃({timeout}초) 초과")
    except Exception as e:
        return _Fail(f"실행 실패: {type(e).__name__}: {str(e)[-200:]}")


def last_error(stderr):
    lines = [l.strip() for l in (stderr or "").splitlines() if l.strip()]
    err = [l for l in lines if l.startswith("ERROR")]
    return (err[-1] if err else (lines[-1] if lines else "(출력 없음)"))[:200]


def probe(url):
    """(id, live_status, title, release_timestamp) 또는 None"""
    r = run(["yt-dlp", "--skip-download", "--ignore-no-formats-error", "--no-warnings",
             "--print", "%(id)s\t%(live_status)s\t%(title)s\t%(release_timestamp)s",
             *base, url], timeout=120)
    for line in (r.stdout or "").splitlines():
        parts = line.split("\t")
        if len(parts) == 4 and len(parts[0]) == 11:
            ts = int(parts[3]) if parts[3].isdigit() else 0
            return parts[0], parts[1], parts[2], ts
    return None


def candidates():
    """채널 /streams 탭 최근 5건의 videoId"""
    r = run(["yt-dlp", "--flat-playlist", "--playlist-end", "5", "--print", "%(id)s",
             *base, f"https://www.youtube.com/channel/{CHANNEL['id']}/streams"], timeout=120)
    return [l.strip() for l in (r.stdout or "").splitlines() if len(l.strip()) == 11]


def already_done(vid):
    idx = os.path.join("transcripts", "index.json")
    try:
        e = json.load(open(idx, encoding="utf-8")).get(vid, {})
    except Exception:
        e = {}
    return e.get("ok") and os.path.exists(os.path.join("transcripts", f"{vid}.enc"))


def find_live():
    """라이브가 시작될 때까지 기다린다. (id, title, release_ts) 또는 None"""
    want = os.environ.get("VIDEO_ID", "").strip()
    # ★26 videoId 를 지정하지 않으면 월나우만 녹음한다(클로징벨 등 다른 라이브는 건너뜀)
    pat = None if want else re.compile(os.environ.get("TITLE_FILTER", "").strip() or WALLNOW_PAT)
    now = datetime.now(KST)
    if want:
        until = now + timedelta(minutes=90)
    else:
        poll = os.environ.get("POLL_UNTIL_KST", "").strip()
        if poll:
            hh, mm = map(int, poll.split(":"))
            until = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        else:
            until = CLOCK["deadline"]      # ★27
        print(f"[i] {market_clock.describe(CLOCK)}")
    print(f"[i] 라이브 찾기: {'videoId ' + want if want else '채널 ' + CHANNEL['name']} — {until:%H:%M} KST까지")
    finished = set()          # 이미 끝났거나 라이브가 아닌 영상은 다시 묻지 않는다
    skipped = set()           # ★26 제목 필터로 건너뛴 라이브(로그는 한 번만)
    while True:
        ids = [want] if want else ([None] + candidates())
        seen = []
        for vid in ids:
            if vid in finished:
                continue
            url = (f"https://www.youtube.com/watch?v={vid}" if vid
                   else f"https://www.youtube.com/channel/{CHANNEL['id']}/live")
            p = probe(url)
            # ★29 차단 판단은 개별 영상 조회만 센다. 채널 /live 는 라이브가 없으면 원래 응답이 없어서(11/15 확인)
            #     그것까지 세면 방송 없는 날 2시간 대기 동안 비율이 떨어져 '확인 불가'로 잘못 실패한다.
            if vid:
                PROBES["total"] += 1
                if p and p[1] in KNOWN_STATUS:
                    PROBES["known"] += 1
            if not p:
                continue
            pid, status, title, rts = p
            seen.append(f"{pid}:{status}")
            if status == "is_live":
                if already_done(pid):
                    print(f"[i] {pid} 이미 받아 둠 — 건너뜀")
                    finished.add(pid)
                elif pat and not pat.search(title):
                    if pid not in skipped:
                        print(f"[i] {pid} 월나우가 아닌 라이브 — 건너뜀: {title}")
                        skipped.add(pid)
                    finished.add(pid)
                else:
                    print(f"[+] 라이브 발견: {pid} {title}")
                    return pid, title, rts
            elif status in ("was_live", "not_live", "post_live") and vid:
                finished.add(vid)
        # ★25 지정한 영상이 이미 끝났으면 90분을 기다리지 않는다(넘겨받은 러너가 방송 뒤에 뜬 경우)
        if want and want in finished:
            print(f"[i] {want} 방송이 이미 끝남")
            return None
        print(f"[i] {datetime.now(KST):%H:%M:%S} 확인 {len(ids)}건 → {' '.join(seen) or '응답 없음'}")
        if datetime.now(KST) >= until:
            return None
        time.sleep(POLL_SEC)


def record(vid):
    """방송 처음부터 끝까지 오디오를 받는다. (파일 경로, 녹음 종료 epoch, 오류)"""
    url = f"https://www.youtube.com/watch?v={vid}"
    errs = []
    attempts = [(c, True) for c in ("default", "web_safari", "tv")] + [("default", False)]
    # ★25 한 묶음이 다 실패해도 방송 중이면 REC_RETRY_MIN 분 동안 되풀이한다
    deadline = time.time() + REC_RETRY_MIN * 60
    rnd = 0
    while True:
        rnd += 1
        res, live = _record_round(vid, url, attempts, errs)
        if res:
            return res, time.time(), ""
        if not live:
            break
        if time.time() + REC_RETRY_GAP >= deadline:
            break
        print(f"[i] 녹음 {rnd}회차 실패 — {REC_RETRY_GAP}초 뒤 다시 시도")
        time.sleep(REC_RETRY_GAP)
    return None, time.time(), " | ".join(errs)[-600:]


def _record_round(vid, url, attempts, errs):
    """방식 묶음을 한 번 돈다. (파일 경로 또는 None, 아직 방송 중인지)"""
    for client, from_start in attempts:
        shutil.rmtree(TMP, ignore_errors=True)
        os.makedirs(TMP, exist_ok=True)
        args = ["yt-dlp", "-f", "bestaudio/best", "--no-part",
                "--retries", "10", "--fragment-retries", "10", "--socket-timeout", "30",
                "--extractor-args", f"youtube:player_client={client}",
                "-o", os.path.join(TMP, "%(id)s.%(ext)s"), *base, url]
        if from_start:
            args.insert(1, "--live-from-start")
        t0 = time.time()
        print(f"[i] 녹음 시작: client={client} live_from_start={from_start}")
        r = run(args, timeout=REC_TIMEOUT)
        files = [p for p in glob.glob(os.path.join(TMP, f"{vid}*"))
                 if not p.endswith((".json", ".ytdl")) and os.path.getsize(p) > 1_000_000]
        took = int(time.time() - t0)
        if files:
            print(f"[i] 녹음 끝: {took}초, {os.path.getsize(files[0]) // 1_000_000}MB")
            return max(files, key=os.path.getsize), True
        errs.append(f"[{client}/{'start' if from_start else 'now'}] {last_error(r.stderr)}")
        print("[!] " + errs[-1])
        # 방송이 이미 끝났으면(멤버십 전환 등) 더 시도해도 소용없다
        p = probe(url)
        if not p or p[1] != "is_live":
            return None, False
        time.sleep(5)
    return None, True


def still_live(vid):
    p = probe(f"https://www.youtube.com/watch?v={vid}")
    return bool(p and p[1] == "is_live")


def hand_off(vid):
    """★25 새 러너(다른 IP)로 record-live 를 다시 실행한다. 성공하면 True"""
    nxt = ATTEMPT + 1
    r = run(["gh", "workflow", "run", "record-live.yml", "--ref", "main",
             "-f", f"video_id={vid}", "-f", f"attempt={nxt}"], timeout=60)
    if r.returncode != 0:
        print(f"[!] 다음 러너 실행 실패: {last_error(r.stderr)}")
        return False
    print(f"[i] 다음 러너({nxt}/{MAX_RUNNERS}) 실행 요청")
    return True


RUNNER_KIND = os.environ.get("RUNNER_KIND", "github")


def home_state():
    """★30 오늘(03:00 KST 이후) 노트북 녹음 실행 상태: 'active'(진행 중) / 'done_ok' / 'none'"""
    r = run(["gh", "run", "list", "-w", "record-live.yml", "-L", "20",
             "--json", "displayTitle,status,conclusion,createdAt"], timeout=60)
    try:
        runs = json.loads(r.stdout or "[]")
    except Exception:
        return "none"
    since = datetime.now(KST).replace(hour=3, minute=0, second=0, microsecond=0)
    mine = [x for x in runs if "[home]" in x.get("displayTitle", "")
            and datetime.fromisoformat(x["createdAt"].replace("Z", "+00:00")) >= since]
    if any(x.get("status") == "in_progress" for x in mine):
        return "active"
    if any(x.get("conclusion") == "success" for x in mine):
        return "done_ok"
    return "none"


def yield_to_home(vid):
    """★30 GitHub 러너: 노트북이 녹음 중이면 기다린다. 노트북이 성공하면 True(물러남)"""
    if RUNNER_KIND != "github":
        return False
    st = home_state()
    if st == "none":
        return False
    print(f"[i] 집 노트북 녹음 상태: {st} — 노트북 결과를 기다림")
    while st == "active" and still_live(vid):
        time.sleep(60)
        st = home_state()
    if st == "active":
        # 방송은 끝났고 노트북은 받아쓰기 중일 수 있다 — 최대 40분 더 기다린다
        for _ in range(40):
            time.sleep(60)
            st = home_state()
            if st != "active":
                break
    print(f"[i] 집 노트북 녹음 결과: {st}")
    return st == "done_ok"


def audio_seconds(path):
    r = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "csv=p=0", path], timeout=60)
    try:
        return float((r.stdout or "0").strip())
    except ValueError:
        return 0.0


def bucketize(pairs, bucket=30):
    """[(초, 텍스트)] → '[HH:MM:SS] …' 30초 블록 문자열 (수집기와 같은 형식)"""
    blocks, cur, buf, last = [], None, [], None
    for t, txt in pairs:
        if txt == last:
            continue
        last = txt
        k = int(t // bucket) * bucket
        if cur is None:
            cur = k
        if k != cur:
            if buf:
                blocks.append((cur, " ".join(buf)))
            cur, buf = k, []
        buf.append(txt)
    if buf:
        blocks.append((cur, " ".join(buf)))
    out = []
    for t, txt in blocks:
        hh, rem = divmod(int(t), 3600)
        mm, ss = divmod(rem, 60)
        out.append(f"[{hh:02d}:{mm:02d}:{ss:02d}] {txt}")
    return "\n".join(out)


def encrypt_to(text, dest):
    src = os.path.join(TMP, "_plain.txt")
    with open(src, "w", encoding="utf-8") as f:
        f.write(text)
    r = subprocess.run(["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "200000",
                        "-salt", "-a", "-in", src, "-out", dest, "-pass", "env:TRANSCRIPT_KEY"],
                       capture_output=True, text=True)
    os.remove(src)
    if r.returncode != 0:
        raise SystemExit("[!] 암호화 실패: " + (r.stderr or "")[-300:])


def vtt_to_pairs(path):
    """★23 VTT → [(초, 텍스트)] (수집기 vtt_to_text 와 같은 규칙)"""
    tag = re.compile(r"<[^>]+>")
    cues, cur_t = [], None
    for raw in open(path, encoding="utf-8", errors="ignore"):
        line = raw.rstrip("\n")
        m = re.match(r"(\d{2}):(\d{2}):(\d{2})\.\d{3}\s+-->", line)
        if m:
            cur_t = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
            continue
        if not line.strip() or line.startswith(("WEBVTT", "Kind:", "Language:", "NOTE")):
            continue
        if cur_t is None:
            continue
        txt = tag.sub("", line).strip()
        if txt:
            cues.append((cur_t, txt))
    return cues


def recent_broadcast():
    """★23 라이브를 놓쳤을 때: 채널 /streams 에서 최근 6시간 안에 끝난 방송 하나 (id, title, ts) 또는 None"""
    # 놓친 방송을 고를 때는 다른 라이브(브레이킹 뉴스 등)를 잘못 고르지 않도록 기본으로 월나우만 본다.
    pat = re.compile(os.environ.get("TITLE_FILTER", "").strip() or WALLNOW_PAT)
    want = os.environ.get("VIDEO_ID", "").strip()
    for vid in ([want] if want else candidates()):
        p = probe(f"https://www.youtube.com/watch?v={vid}")
        if not p:
            continue
        pid, status, title, rts = p
        if status not in ("was_live", "post_live", "is_live"):
            continue
        if rts and rts < time.time() - 6 * 3600:
            continue
        if already_done(pid) or not pat.search(title):
            continue
        return pid, title, rts
    return None


def caption_fallback(vid):
    """★23 녹음 대신 유튜브 자막을 받는다. (pairs, lang, 오류)"""
    url = f"https://www.youtube.com/watch?v={vid}"
    now = datetime.now(KST)
    cap = CLOCK["caption_cap"]              # ★27
    wait_min = int(os.environ.get("CAPTION_WAIT_MIN") or 60)
    until = min(now + timedelta(minutes=wait_min), max(cap, now))
    print(f"[i] 자막 대체 시도: {vid} — {until:%H:%M} KST까지 {CAPTION_POLL_SEC // 60}분 간격")
    last = ""
    while True:
        for client in CLIENTS:
            shutil.rmtree(TMP, ignore_errors=True)
            os.makedirs(TMP, exist_ok=True)
            r = run(["yt-dlp", "--skip-download", "--ignore-no-formats-error", "--no-abort-on-error",
                     "--write-auto-subs", "--write-subs", "--sub-langs", "ko.*,ko",
                     "--sub-format", "vtt/best", "--retries", "3", "--socket-timeout", "30",
                     "--extractor-args", f"youtube:player_client={client}",
                     "-o", os.path.join(TMP, "%(id)s"), *base, url], timeout=300)
            vtts = sorted(glob.glob(os.path.join(TMP, "*.vtt")))
            if vtts:
                pick = vtts[0]
                m = re.search(r"\.([A-Za-z\-]+)\.vtt$", os.path.basename(pick))
                pairs = vtt_to_pairs(pick)
                if pairs:
                    print(f"[+] 자막 받음: client={client} {os.path.basename(pick)}")
                    return pairs, (m.group(1) if m else "ko"), ""
            err = r.stderr or r.stdout or ""
            if MEMBERS.search(err):
                return None, None, f"멤버십 전용으로 바뀌어 자막도 받을 수 없음 [{client}]"
            last = f"[{client}] {last_error(err) if err.strip() else '자막 트랙 없음(아직 처리 중일 수 있음)'}"
            time.sleep(2)
        print(f"[i] {datetime.now(KST):%H:%M:%S} 자막 아직 없음 — {last}")
        if datetime.now(KST) >= until:
            return None, None, f"{until:%H:%M} KST까지 자막 없음 — {last}"[:400]
        time.sleep(CAPTION_POLL_SEC)


def save(vid, title, ts, dur, body, source_note, lang, client, extra):
    """수집기와 같은 형식으로 _out/<id>.enc 와 _out/live/<id>.json 을 남긴다."""
    header = (f"# videoId: {vid}\n# channel: {CHANNEL['name']}\n# title: {title}\n"
              f"# uploaded_kst: {datetime.fromtimestamp(ts, KST):%Y-%m-%d %H:%M KST}\n"
              f"# uploaded_epoch: {ts}\n# duration_sec: {dur}\n"
              f"# source: {source_note}\n"
              f"# lang: {lang}\n# client: {client}\n"
              + "".join(f"# {k}: {v}\n" for k, v in extra.get("header", {}).items())
              + "# note: 30초 단위 블록, [HH:MM:SS]는 영상 내 위치\n\n")
    encrypt_to(header + body + "\n", os.path.join(STAGE, f"{vid}.enc"))
    entry = {"ok": True, "channel": CHANNEL["key"], "title": title,
             "uploaded_epoch": ts, "duration_sec": dur, "lang": lang,
             "chars": len(body), "live_record": True, **extra.get("entry", {})}
    json.dump(entry, open(os.path.join(STAGE, "live", f"{vid}.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1, sort_keys=True)


def fallback(vid, title, rts, why):
    """★23 녹음 실패 → 자막 대체. 결과 한 줄을 남긴다."""
    print(f"[!] 녹음 실패({why}) → 자막 대체")
    pairs, lang, err = caption_fallback(vid)
    if not pairs:
        result(f"failed: {vid} 녹음 실패({why}), 자막 대체도 실패 — {err}")
        return
    body = bucketize(pairs)
    ts = rts or int(time.time())
    dur = int(pairs[-1][0]) + 30
    save(vid, title, ts, dur, body, "caption (라이브 녹음 실패 → 유튜브 자막으로 대체)", lang,
         "live-record-caption",
         {"header": {"record_failed": why[:120]},
          "entry": {"source": "caption", "caption_fallback": True}})
    result(f"caption: {vid} {len(body)}자 (녹음 실패 → 자막 대체: {why[:80]})")


def deadline_if_passed():
    """★32 라이브 찾기 마감을 이미 지난 실행이면 그 마감 시각을 돌려준다(아니면 None).

    VIDEO_ID 를 지정한 수동 실행은 마감과 무관하게 그 영상만 기다리므로 빼고,
    POLL_UNTIL_KST 를 지정했으면 그 시각을 마감으로 본다.
    """
    if os.environ.get("VIDEO_ID", "").strip():
        return None
    now = datetime.now(KST)
    poll = os.environ.get("POLL_UNTIL_KST", "").strip()
    if poll:
        try:
            hh, mm = map(int, poll.split(":"))
            until = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        except ValueError:
            until = CLOCK["deadline"]
    else:
        until = CLOCK["deadline"]
    return until if now >= until else None


def main():
    late = deadline_if_passed()
    if late:
        # ★32 밤에 뒤늦게 뜬 예약 실행 — 조회 한 번 하고 '확인 불가' 실패 메일을 보내지 않는다
        result(f"skipped: 라이브 찾기 마감({late:%H:%M} KST)이 이미 지난 실행 — 조용히 건너뜀")
        return
    found = find_live()
    if not found:
        # ★23 늦게 떠서 방송을 놓쳤을 수 있다 → 최근에 끝난 방송이 있으면 자막으로 대체
        late = recent_broadcast()
        if not late:
            total, known = PROBES["total"], PROBES["known"]
            if total and known * 2 < total:
                # ★29 상태를 거의 못 읽었으면 '방송 없음'이 아니라 '확인 불가'
                result(f"failed: 월나우 확인 불가 — YouTube 봇 차단으로 영상 상태를 읽지 못함"
                       f"(상태 확인 {known}/{total}건). YT_COOKIES 갱신이 필요할 수 있음")
                return
            result(f"no_live: 마감까지 라이브가 시작되지 않음(상태 확인 {known}/{total}건)")
            return
        fallback(*late, "라이브를 놓침(실행이 방송 뒤에 시작)")
        return
    vid, title, rts = found
    if yield_to_home(vid):
        result(f"yielded: {vid} 집 노트북이 녹음함 — GitHub 러너는 물러남")
        return
    rec_start = time.time()
    apath, rec_end, err = record(vid)
    if not apath:
        # ★25 방송 중이고 넘길 러너가 남았으면 자막 대체 대신 다음 러너에 맡긴다
        if ATTEMPT < MAX_RUNNERS and still_live(vid) and hand_off(vid):
            result(f"handoff: {vid} 러너 {ATTEMPT}/{MAX_RUNNERS} 녹음 실패 → 다음 러너로 넘김 — {err[-150:]}")
            return
        fallback(vid, title, rts, f"녹음 오류(러너 {ATTEMPT}/{MAX_RUNNERS}) — {err[-150:]}")
        return

    adur = audio_seconds(apath)
    # 방송 길이 추정: 실제 시작 시각(release_timestamp)부터 녹음 종료까지. 모르면 녹음 시간.
    expect = rec_end - (rts if rts and rts <= rec_start else rec_start)
    coverage = round(min(1.0, adur / expect), 2) if expect > 0 and adur else 0.0
    print(f"[i] 오디오 {int(adur)}초 / 방송 추정 {int(expect)}초 → 포함률 {coverage}")
    if coverage < MIN_COVERAGE:
        os.remove(apath)
        fallback(vid, title, rts, f"받은 오디오가 방송의 {int(coverage * 100)}%뿐")
        return

    from faster_whisper import WhisperModel
    t0 = time.time()
    try:
        model = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8")
        segs, _ = model.transcribe(apath, language="ko", vad_filter=True, beam_size=5,
                                   initial_prompt=DOMAIN_PROMPT)
        pairs = [(s.start, s.text.strip()) for s in segs if s.text.strip()]
    except Exception as e:        # ★23 받아쓰기가 죽어도 자막 대체로 넘어간다
        os.remove(apath)
        fallback(vid, title, rts, f"받아쓰기 오류 — {type(e).__name__}: {str(e)[-120:]}")
        return
    finally:
        if os.path.exists(apath):
            os.remove(apath)      # 음성 파일은 즉시 삭제
    print(f"[i] 받아쓰기 {int(time.time() - t0)}초")
    if not pairs:
        fallback(vid, title, rts, "받아쓰기 결과가 비어 있음")
        return

    body = bucketize(pairs)
    ts = rts or int(rec_start)
    save(vid, title, ts, int(adur), body, "audio (라이브 녹음 후 음성 받아쓰기(Whisper))",
         f"whisper-{WHISPER_MODEL}", "live-record",
         {"header": {"live_coverage": coverage},
          "entry": {"source": "audio", "coverage": coverage}})
    result(f"recorded: {vid} {len(body)}자, 포함률 {coverage}")


try:
    main()
finally:
    shutil.rmtree(TMP, ignore_errors=True)
    if os.path.exists("cookies.txt"):
        os.remove("cookies.txt")
