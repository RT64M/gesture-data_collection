from __future__ import annotations

from typing import Any
from urllib.parse import quote

from gesture_eval.web.templates import (
    collect_count_choices,
    experience_choices,
    frequency_choices,
    hand_choices,
    h,
    mediapipe_config,
    normalize_lang,
    select_static,
    textarea_field,
    tr,
)


def page(title: str, body: str, message: str = "", lang: str = "zh") -> bytes:
    lang = normalize_lang(lang)
    message_html = f'<p class="notice">{h(tr(lang, "msg." + message) if not message.startswith("msg.") else tr(lang, message))}</p>' if message else ""
    html = f"""<!doctype html>
<html lang="{h(lang)}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{h(title)}</title>
  <link rel="stylesheet" href="/static/collect.css">
</head>
<body>
  <header>
    <nav>
      <strong>{h(tr(lang, "collect.title"))}</strong>
      <span class="spacer"></span>
      <a data-lang-switch="zh" href="?lang=zh">{h(tr(lang, "lang.zh"))}</a>
      <a data-lang-switch="en" href="?lang=en">{h(tr(lang, "lang.en"))}</a>
    </nav>
  </header>
  <main>
    {message_html}
    {body}
  </main>
  <script src="/static/collect.js"></script>
</body>
</html>
"""
    return html.encode("utf-8")


def collect_start_page(screenshot_count: int, message: str = "", lang: str = "zh") -> bytes:
    disabled = " disabled" if screenshot_count <= 0 else ""
    warning = f'<p class="notice">{h(tr(lang, "collect.no_screenshots"))}</p>' if screenshot_count <= 0 else ""
    body = f"""
    <h1>{h(tr(lang, "collect.start"))}</h1>
    {warning}
    <section class="panel">
      <form method="post" action="/collect/start">
        <div class="field">
          <label for="collect-username">{h(tr(lang, 'collect.username'))}</label>
          <input id="collect-username" name="username" autocomplete="off" required>
        </div>
        {select_static('sampling_mode', tr(lang, 'collect.sampling_mode'), [('random', tr(lang, 'collect.random')), ('sequential', tr(lang, 'collect.sequential'))], 'random')}
        {select_static('target_count', tr(lang, 'collect.target_count'), collect_count_choices(lang), 'all', required=True)}
        <button type="submit"{disabled}>{h(tr(lang, "collect.start"))}</button>
      </form>
    </section>
    """
    return page(tr(lang, "collect.title"), body, message, lang)


def collect_confirm_user_page(user: dict[str, Any], sampling_mode: str, target_count: str, message: str = "", lang: str = "zh") -> bytes:
    questionnaire = tr(lang, "questionnaire.completed") if int(user.get("questionnaire_completed", 0)) else "-"
    body = f"""
    <h1>{h(tr(lang, "collect.confirm_title"))}</h1>
    <section class="panel">
      <p>{h(tr(lang, "collect.confirm_body"))}</p>
      <table>
        <tbody>
          <tr><th>{h(tr(lang, "table.user"))}</th><td>{h(user['display_name'])}<br><code>{h(user['user_id'])}</code></td></tr>
          <tr><th>{h(tr(lang, "table.screenshots"))}</th><td>{user.get('screenshot_count', 0)}</td></tr>
          <tr><th>{h(tr(lang, "table.expressions"))}</th><td>{user.get('record_count', 0)}</td></tr>
          <tr><th>{h(tr(lang, "questionnaire.title"))}</th><td>{h(questionnaire)}</td></tr>
        </tbody>
      </table>
      <form method="post" action="/collect/confirm-user">
        <input type="hidden" name="user_id" value="{h(user['user_id'])}">
        <input type="hidden" name="sampling_mode" value="{h(sampling_mode)}">
        <input type="hidden" name="target_count" value="{h(target_count)}">
        <button type="submit">{h(tr(lang, "collect.confirm_use"))}</button>
      </form>
    </section>
    """
    return page(tr(lang, "collect.confirm_title"), body, message, lang)


def collect_session_page(
    session: dict[str, Any],
    item: dict[str, Any],
    message: str = "",
    lang: str = "zh",
    mediapipe_assets: str = "cdn",
) -> bytes:
    completed = int(item.get("completed_count", 0))
    total = int(item.get("total_count", 0))
    current = completed + 1
    mp_config = mediapipe_config(mediapipe_assets)
    image_url = f"/collect/media/screenshot/{quote(str(item['screenshot_id']))}"
    body = f"""
    <h1>{h(tr(lang, "collect.title"))}</h1>
    <section class="panel">
      <p class="muted">{h(tr(lang, "collect.progress"))}: {current} / {total}</p>
      <p>{h(tr(lang, "collect.record_hint"))}</p>
      <p class="notice">{h(tr(lang, "collect.original_video_notice"))}</p>
      <div class="collect-layout">
        <div class="collect-screenshot-stage">
          <img id="screenshot-image" src="{h(image_url)}" alt="{h(tr(lang, 'screenshot.preview'))}">
          <canvas id="screenshot-canvas" class="landmark-canvas"></canvas>
        </div>
        <div class="collect-camera-panel">
          <div class="collect-camera-stage">
            <video id="preview" playsinline></video>
            <canvas id="video-canvas" class="landmark-canvas"></canvas>
          </div>
          <div class="actions">
            <button type="button" id="record-again" class="secondary" disabled>{h(tr(lang, "collect.record_again"))}</button>
          </div>
        </div>
      </div>
      <p id="mediapipe-status" class="muted">{h(tr(lang, "collect.mediapipe_loading"))}</p>
      <p id="recording-status" class="muted"></p>
      <form id="collection-form" method="post" enctype="multipart/form-data" action="/collect/session/{h(session['session_id'])}/items/{h(item['item_id'])}/submit">
        <input type="hidden" name="video_blob_marker" value="1">
        <input type="hidden" id="hand-detected-field" name="hand_detected" value="false">
        {textarea_field('self_gesture_description', tr(lang, 'field.self_gesture'), required=True)}
        {textarea_field('self_intent_description', tr(lang, 'field.self_intent'), required=True)}
        <button type="submit">{h(tr(lang, "collect.submit_item"))}</button>
      </form>
    </section>
    <script type="module">
    import {{ FilesetResolver, HandLandmarker }} from "{mp_config['module_url']}";
    const againButton = document.getElementById('record-again');
    const preview = document.getElementById('preview');
    const videoCanvas = document.getElementById('video-canvas');
    const videoCtx = videoCanvas.getContext('2d');
    const screenshotImage = document.getElementById('screenshot-image');
    const screenshotCanvas = document.getElementById('screenshot-canvas');
    const screenshotCtx = screenshotCanvas.getContext('2d');
    const form = document.getElementById('collection-form');
    const statusText = document.getElementById('recording-status');
    const mediapipeStatus = document.getElementById('mediapipe-status');
    const handDetectedField = document.getElementById('hand-detected-field');
    const mpConfig = {mp_config!r};
    let stream = null, recorder = null, chunks = [], recordedBlob = null;
    let handDetectedDuringRecording = false, isRecording = false, handLandmarker = null, lastVideoTime = -1;
    const HAND_CONNECTIONS = [[0,1],[1,2],[2,3],[3,4],[0,5],[5,6],[6,7],[7,8],[5,9],[9,10],[10,11],[11,12],[9,13],[13,14],[14,15],[15,16],[13,17],[17,18],[18,19],[19,20],[0,17]];
    async function initMediaPipe() {{
      try {{
        const vision = await FilesetResolver.forVisionTasks(mpConfig.wasmRoot);
        handLandmarker = await HandLandmarker.createFromOptions(vision, {{ baseOptions: {{ modelAssetPath: mpConfig.modelPath }}, runningMode: 'VIDEO', numHands: 2, minHandDetectionConfidence: 0.5, minHandPresenceConfidence: 0.5, minTrackingConfidence: 0.5 }});
        mediapipeStatus.textContent = {tr(lang, "collect.mediapipe_ready")!r};
      }} catch (error) {{
        console.error(error);
        mediapipeStatus.textContent = {tr(lang, "collect.mediapipe_error")!r};
      }}
    }}
    function resizeCanvas(canvas, anchor) {{
      const rect = anchor.getBoundingClientRect();
      const width = Math.max(1, Math.floor(rect.width));
      const height = Math.max(1, Math.floor(rect.height));
      if (canvas.width !== width || canvas.height !== height) {{ canvas.width = width; canvas.height = height; }}
    }}
    function drawLandmarks(ctx, canvas, anchor, landmarks) {{
      resizeCanvas(canvas, anchor);
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.lineWidth = 3; ctx.strokeStyle = '#00d084'; ctx.fillStyle = '#ff375f';
      for (const hand of landmarks) {{
        for (const [start, end] of HAND_CONNECTIONS) {{
          const a = hand[start], b = hand[end];
          ctx.beginPath(); ctx.moveTo(a.x * canvas.width, a.y * canvas.height); ctx.lineTo(b.x * canvas.width, b.y * canvas.height); ctx.stroke();
        }}
        for (const point of hand) {{ ctx.beginPath(); ctx.arc(point.x * canvas.width, point.y * canvas.height, 4, 0, Math.PI * 2); ctx.fill(); }}
      }}
    }}
    async function landmarkLoop() {{
      if (stream && preview.srcObject && handLandmarker && preview.readyState >= 2) {{
        const now = performance.now();
        if (preview.currentTime !== lastVideoTime) {{
          lastVideoTime = preview.currentTime;
          const result = handLandmarker.detectForVideo(preview, now);
          if (result.landmarks && result.landmarks.length > 0) {{
            drawLandmarks(videoCtx, videoCanvas, preview, result.landmarks);
            drawLandmarks(screenshotCtx, screenshotCanvas, screenshotImage, result.landmarks);
            if (isRecording) {{ handDetectedDuringRecording = true; handDetectedField.value = 'true'; }}
          }} else {{
            resizeCanvas(videoCanvas, preview); videoCtx.clearRect(0, 0, videoCanvas.width, videoCanvas.height);
            resizeCanvas(screenshotCanvas, screenshotImage); screenshotCtx.clearRect(0, 0, screenshotCanvas.width, screenshotCanvas.height);
          }}
        }}
      }}
      requestAnimationFrame(landmarkLoop);
    }}
    async function ensureStream() {{
      if (!stream) stream = await navigator.mediaDevices.getUserMedia({{ video: true, audio: false }});
      preview.srcObject = stream; preview.muted = true; await preview.play();
    }}
    async function startRecording() {{
      await ensureStream();
      chunks = []; recordedBlob = null; handDetectedDuringRecording = false; handDetectedField.value = 'false'; isRecording = true;
      recorder = new MediaRecorder(stream, {{ mimeType: 'video/webm' }});
      recorder.ondataavailable = event => {{ if (event.data.size > 0) chunks.push(event.data); }};
      recorder.onstop = () => {{
        recordedBlob = new Blob(chunks, {{ type: 'video/webm' }}); isRecording = false;
        resizeCanvas(videoCanvas, preview); videoCtx.clearRect(0, 0, videoCanvas.width, videoCanvas.height);
        statusText.textContent = {tr(lang, "collect.video_ready")!r}; againButton.disabled = false;
      }};
      recorder.start(); againButton.disabled = true; statusText.textContent = '';
      setTimeout(() => {{ if (recorder && recorder.state === 'recording') recorder.stop(); }}, 3000);
    }}
    async function startCountdownAndRecord() {{
      let remaining = 3;
      statusText.textContent = {tr(lang, "collect.countdown")!r}.replace('{{seconds}}', remaining);
      const timer = setInterval(() => {{
        remaining -= 1;
        if (remaining <= 0) {{ clearInterval(timer); statusText.textContent = {tr(lang, "collect.recording")!r}; startRecording(); }}
        else statusText.textContent = {tr(lang, "collect.countdown")!r}.replace('{{seconds}}', remaining);
      }}, 1000);
    }}
    againButton.addEventListener('click', () => {{
      recordedBlob = null; handDetectedDuringRecording = false; handDetectedField.value = 'false'; statusText.textContent = ''; againButton.disabled = true; startCountdownAndRecord();
    }});
    form.addEventListener('submit', async event => {{
      event.preventDefault();
      if (!recordedBlob) {{ alert({tr(lang, "collect.video_required")!r}); return; }}
      if (!handDetectedDuringRecording) {{ alert({tr(lang, "collect.hand_required")!r}); return; }}
      const data = new FormData(form);
      data.set('hand_detected', handDetectedField.value);
      data.append('video_file', recordedBlob, 'gesture.webm');
      const response = await fetch(form.action, {{ method: 'POST', body: data }});
      window.location.href = response.redirected ? response.url : (response.url || window.location.href);
    }});
    initMediaPipe().then(() => {{ requestAnimationFrame(landmarkLoop); startCountdownAndRecord(); }});
    </script>
    """
    return page(tr(lang, "collect.title"), body, message, lang)


def collect_review_page(preview: dict[str, Any], upload_enabled: bool, message: str = "", lang: str = "zh") -> bytes:
    session = preview["session"]
    rows = "".join(
        f"""<tr>
          <td><code>{h(record['record_id'])}</code></td>
          <td><code>{h(record['screenshot_id'])}</code><br><img class="thumb" src="/collect/media/screenshot/{quote(str(record['screenshot_id']))}" alt="{h(tr(lang, 'screenshot.preview'))}"></td>
          <td><video controls preload="metadata" src="/collect/media/record/{quote(str(record['record_id']))}"></video></td>
          <td>{h(record['self_gesture_description'])}</td>
          <td>{h(record['self_intent_description'])}</td>
        </tr>"""
        for record in preview["records"]
    )
    disabled = "" if upload_enabled else " disabled"
    upload_notice = "" if upload_enabled else f'<p class="notice">{h(tr(lang, "collect.upload_unavailable"))}</p>'
    body = f"""
    <h1>{h(tr(lang, "collect.review"))}</h1>
    <section class="panel">
      <p class="muted">Session: <code>{h(session['session_id'])}</code> · {h(tr(lang, "table.user"))}: {h(preview['user'].get('display_name', ''))}</p>
      <p>{h(tr(lang, "imports.record_count"))}: {len(preview['records'])} · {h(tr(lang, "questionnaire.title"))}: {h(tr(lang, "filter.yes" if preview.get('questionnaire') else "filter.no"))}</p>
      <div class="actions">
        <a class="button" href="/collect/session/{h(session['session_id'])}/package.zip">{h(tr(lang, "collect.download_package"))}</a>
        <form method="post" action="/collect/session/{h(session['session_id'])}/upload">
          <button type="submit"{disabled}>{h(tr(lang, "collect.upload_package"))}</button>
        </form>
      </div>
      {upload_notice}
    </section>
    <section class="panel">
      <div class="table-scroll"><table>
        <thead><tr><th>{h(tr(lang, "table.id"))}</th><th>{h(tr(lang, "table.screenshot"))}</th><th>{h(tr(lang, "table.video"))}</th><th>{h(tr(lang, "table.gesture"))}</th><th>{h(tr(lang, "table.intent"))}</th></tr></thead>
        <tbody>{rows}</tbody>
      </table></div>
    </section>
    """
    return page(tr(lang, "collect.review"), body, message, lang)


def collect_finished_page(session: dict[str, Any], needs_questionnaire: bool, message: str = "", lang: str = "zh") -> bytes:
    next_link = f"/collect/questionnaire/{session['user_id']}" if needs_questionnaire else "/collect"
    next_text = tr(lang, "questionnaire.title") if needs_questionnaire else tr(lang, "collect.back_home")
    body = f"""
    <h1>{h(tr(lang, "collect.finished"))}</h1>
    <section class="panel">
      <p>{h(tr(lang, "collect.finished_body"))}</p>
      <a class="button" href="{h(next_link)}">{h(next_text)}</a>
    </section>
    """
    return page(tr(lang, "collect.finished"), body, message, lang)


def questionnaire_page(user: dict[str, Any], message: str = "", lang: str = "zh", next_session: str = "") -> bytes:
    next_input = f'<input type="hidden" name="next_session" value="{h(next_session)}">' if next_session else ""
    body = f"""
    <h1>{h(tr(lang, "questionnaire.title"))}</h1>
    <section class="panel">
      <p>{h(tr(lang, "questionnaire.intro"))}</p>
      <form method="post" action="/collect/questionnaire/{h(user['user_id'])}">
        {next_input}
        {select_static('computer_use_frequency', tr(lang, 'questionnaire.computer_use_frequency'), frequency_choices(lang), 'daily', required=True)}
        {select_static('vr_experience', tr(lang, 'questionnaire.vr_experience'), experience_choices(lang), 'none', required=True)}
        {select_static('gesture_device_experience', tr(lang, 'questionnaire.gesture_device_experience'), experience_choices(lang), 'beginner', required=True)}
        {select_static('dominant_hand', tr(lang, 'questionnaire.dominant_hand'), hand_choices(lang), 'right', required=True)}
        {textarea_field('notes', tr(lang, 'field.notes'))}
        <button type="submit">{h(tr(lang, "questionnaire.submit"))}</button>
      </form>
    </section>
    """
    return page(tr(lang, "questionnaire.title"), body, message, lang)
