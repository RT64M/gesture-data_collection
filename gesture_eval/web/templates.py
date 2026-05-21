from __future__ import annotations

from pathlib import Path
from typing import Any
from html import escape
from urllib.parse import quote
import json

from gesture_eval.providers import DEFAULT_OLLAMA_BASE_URL, provider_choices, provider_config_for_browser

LANGUAGES = {"en", "zh"}

TRANSLATIONS: dict[str, dict[str, str]] = {
    "en": {
        "app.title": "Gesture Dataset Manager",
        "nav.users": "Users",
        "nav.screenshots": "Screenshots",
        "nav.expressions": "Gesture Data",
        "nav.export": "Export",
        "nav.collect": "Collect",
        "lang.en": "English",
        "lang.zh": "中文",
        "users.title": "Dataset Users",
        "users.add": "Add User Source",
        "users.list": "Users",
        "users.empty": "No user sources yet.",
        "user.edit": "Edit User",
        "user.add_expression": "Add Gesture Data For This User",
        "user.no_expressions": "No gesture data for this user yet.",
        "screenshots.title": "Screenshots",
        "screenshots.add": "Add Screenshot",
        "screenshots.list": "Screenshot Records",
        "screenshots.empty": "No screenshots yet.",
        "screenshots.source.real_upload": "Real screenshot",
        "screenshots.source.ai_generated": "AI generated",
        "screenshots.ai_model.gemini": "Gemini",
        "screenshots.ai_model.gpt_image": "GPT image",
        "screenshot.title": "Screenshot",
        "screenshot.preview": "Preview",
        "screenshot.edit": "Edit Screenshot",
        "screenshot.add_expression": "Add Gesture Data For This Screenshot",
        "screenshot.no_preview": "No local preview",
        "expressions.title": "Gesture Data Management",
        "expressions.list": "Gesture Data Records",
        "expressions.search": "Search records",
        "expressions.empty": "No gesture data yet.",
        "expression.edit": "Edit Gesture Data",
        "export.title": "Export JSONL",
        "field.display_name": "Display name",
        "field.source_note": "Source note",
        "field.screenshot_path": "Screenshot path",
        "field.system_os": "System",
        "field.ui_categories": "UI categories, comma-separated",
        "field.person_categories": "Person categories, comma-separated",
        "field.screen_source": "Screen source",
        "field.screen_generator_version": "Screen generator version",
        "field.notes": "Notes",
        "field.user_source": "User source",
        "field.screenshot": "Screenshot",
        "field.video_path": "Video path",
        "field.self_gesture": "Self gesture description",
        "field.self_intent": "Self intent description",
        "field.output_path": "Output JSONL path",
        "button.create_user": "Create user",
        "button.save_user": "Save user",
        "button.save_screenshot": "Save screenshot",
        "button.save_expression": "Save gesture data",
        "button.add_record": "Add gesture data",
        "button.publish": "Publish",
        "button.unpublish": "Unpublish",
        "button.export": "Export",
        "button.open": "Open",
        "button.delete": "Delete",
        "option.select": "Select...",
        "table.user": "User",
        "table.note": "Note",
        "table.screenshots": "Screenshots",
        "table.expressions": "Gesture Data",
        "table.actions": "Actions",
        "table.id": "ID",
        "table.path": "Path",
        "table.system": "System",
        "table.video": "Video",
        "table.source": "Source",
        "table.ai_model": "AI model",
        "table.gesture": "Gesture",
        "table.intent": "Intent",
        "table.screenshot": "Screenshot",
        "table.judged": "Judged",
        "table.success": "Success",
        "msg.user_created": "User created.",
        "msg.user_updated": "User updated.",
        "msg.user_deleted": "User deleted.",
        "msg.screenshot_created": "Screenshot created.",
        "msg.screenshot_updated": "Screenshot updated.",
        "msg.screenshot_deleted": "Screenshot deleted.",
        "msg.expression_created": "Gesture data created.",
        "msg.expression_updated": "Gesture data updated.",
        "msg.expression_deleted": "Gesture data deleted.",
        "msg.exported": "Exported {count} records.",
        "error.bad_request": "Bad Request",
        "error.server": "Server Error",
        "collect.title": "Collect Data",
        "collect.start": "Start Collection",
        "collect.username": "Username",
        "collect.sampling_mode": "Sampling mode",
        "collect.random": "Random",
        "collect.sequential": "Sequential",
        "collect.target_count": "Screenshots this session",
        "collect.all": "All",
        "collect.no_screenshots": "No screenshots are available. Add screenshots before starting collection.",
        "collect.confirm_title": "Confirm Existing User",
        "collect.confirm_body": "This username already exists. Confirm whether to continue as this dataset user.",
        "collect.confirm_use": "Use this user",
        "collect.progress": "Progress",
        "collect.record_hint": "Record an approximately 3-second gesture video, then immediately describe the action and intent.",
        "collect.countdown": "Starting in {seconds}s...",
        "collect.recording": "Recording...",
        "collect.start_recording": "Start recording",
        "collect.stop_recording": "Stop recording",
        "collect.record_again": "Record again",
        "collect.submit_item": "Submit and continue",
        "collect.video_ready": "Video recorded. Fill in the descriptions below.",
        "collect.video_required": "Please record a video first.",
        "collect.hand_required": "No hand was detected during recording. Please record again with your hand visible.",
        "collect.original_video_notice": "Only the raw hand and background video is saved. The on-screen MediaPipe landmarks are not saved.",
        "collect.mediapipe_loading": "Loading MediaPipe hand tracking...",
        "collect.mediapipe_ready": "MediaPipe hand tracking is ready.",
        "collect.mediapipe_error": "MediaPipe could not be loaded. Check the asset mode or network connection.",
        "collect.finished": "Collection Complete",
        "collect.finished_body": "This collection session is complete.",
        "collect.back_home": "Back to collection start",
        "video.missing": "Video file not found",
        "questionnaire.title": "First-Time Questionnaire",
        "questionnaire.intro": "Please answer this short questionnaire. It is shown only once for this user.",
        "questionnaire.computer_use_frequency": "Computer use frequency",
        "questionnaire.vr_experience": "VR experience",
        "questionnaire.gesture_device_experience": "Touch or gesture device experience",
        "questionnaire.dominant_hand": "Dominant hand",
        "questionnaire.submit": "Submit questionnaire",
        "questionnaire.completed": "Questionnaire completed",
        "choice.daily": "Daily",
        "choice.weekly": "Weekly",
        "choice.monthly": "Monthly",
        "choice.rarely": "Rarely",
        "choice.none": "None",
        "choice.beginner": "Beginner",
        "choice.intermediate": "Intermediate",
        "choice.experienced": "Experienced",
        "choice.left": "Left",
        "choice.right": "Right",
        "choice.both": "Both",
        "msg.questionnaire_saved": "Questionnaire saved.",
    },
    "zh": {},
}

TRANSLATIONS["en"].update(
    {
        "nav.evaluate": "Evaluate",
        "lang.zh": "中文",
        "field.screenshot_file": "Upload screenshot file",
        "field.provider": "Provider",
        "field.target_model": "Target model",
        "field.target_api_key": "Target API key",
        "field.mode": "Mode",
        "field.model_manual": "Manual model name",
        "field.model_select": "Model list",
        "field.api_base_url": "API base URL",
        "field.api_key_env": "API key env name",
        "field.ollama_base_url": "Ollama base URL",
        "field.judge_provider": "Judge provider",
        "field.judge_model": "Judge model",
        "field.judge_api_key": "Judge API key",
        "field.judge_ollama_base_url": "Judge Ollama base URL",
        "field.deepseek_base_url": "DeepSeek base URL",
        "field.deepseek_api_key_env": "DeepSeek API key env name",
        "button.start_evaluation": "Start evaluation",
        "button.refresh_models": "Refresh models",
        "button.view_data": "Data details",
        "table.status": "Status",
        "table.created_at": "Created",
        "table.output_dir": "Output directory",
        "table.summary": "Summary",
        "table.duration": "Duration",
        "msg.evaluation_started": "Evaluation started.",
        "evaluate.title": "Model Evaluation",
        "evaluate.start": "Start Web Evaluation",
        "evaluate.history": "Evaluation Runs",
        "evaluate.empty": "No evaluation runs yet.",
        "evaluate.detail": "Evaluation Run",
        "evaluate.no_records": "No gesture records are available. Add or collect gesture data before starting evaluation.",
        "evaluate.form_help": "Runs execute in the background and write outputs under runs/web_eval/.",
        "evaluate.logs": "Output files",
        "evaluate.data_detail": "Evaluation Data Details",
        "evaluate.report_missing": "Detailed report is not available yet.",
        "evaluate.questionnaires": "Questionnaires",
        "evaluate.key_warning": "API keys are stored in this local SQLite run record in plain text.",
        "evaluate.models_help": "Refresh models, then choose from the model list.",
        "mode.single": "Synchronous: describe gesture and infer intent in one call",
        "mode.two_stage": "Two-step: describe gesture, then infer intent from screenshot",
        "mode.video_only": "Video only: infer intent without screenshot",
        "mode.both": "Run both modes",
        "mode.all": "Run all modes",
        "status.queued": "Queued",
        "status.running": "Running",
        "status.completed": "Completed",
        "status.failed": "Failed",
    }
)

TRANSLATIONS["zh"] = {
    "app.title": "手势数据集管理器",
    "nav.users": "用户来源",
    "nav.screenshots": "截图",
    "nav.expressions": "手势表达",
    "nav.export": "导出",
    "nav.collect": "采集数据",
    "nav.evaluate": "评测",
    "lang.en": "English",
    "lang.zh": "中文",
    "users.title": "数据集用户来源",
    "users.add": "新增用户来源",
    "users.list": "用户来源列表",
    "users.empty": "还没有用户来源。",
    "user.edit": "编辑用户来源",
    "user.add_expression": "为该用户新增表达",
    "user.no_expressions": "该用户还没有手势表达。",
    "screenshots.title": "截图",
    "screenshots.add": "新增截图",
    "screenshots.list": "截图记录",
    "screenshots.empty": "还没有截图。",
    "screenshots.source.real_upload": "真实截图",
    "screenshots.source.ai_generated": "AI 生成",
    "screenshots.ai_model.gemini": "Gemini",
    "screenshots.ai_model.gpt_image": "GPT image",
    "screenshot.title": "截图",
    "screenshot.preview": "预览",
    "screenshot.edit": "编辑截图",
    "screenshot.add_expression": "为该截图新增表达",
    "screenshot.no_preview": "没有本地预览",
    "expressions.title": "手势表达",
    "expressions.list": "表达记录",
    "expressions.search": "查找记录",
    "expressions.empty": "还没有手势表达。",
    "expression.edit": "编辑手势表达",
    "export.title": "导出 JSONL",
    "field.display_name": "显示名称",
    "field.source_note": "来源备注",
    "field.screenshot_path": "截图路径",
    "field.screenshot_file": "上传截图文件",
    "field.system_os": "系统",
    "field.ui_categories": "界面分类，逗号分隔",
    "field.person_categories": "人物分类，逗号分隔",
    "field.screen_source": "截图来源",
    "field.screen_generator_version": "截图生成器版本",
    "field.notes": "备注",
    "field.user_source": "用户来源",
    "field.screenshot": "截图",
    "field.video_path": "视频路径",
    "field.self_gesture": "自我手势描述",
    "field.self_intent": "自我意图描述",
    "field.output_path": "输出 JSONL 路径",
    "field.provider": "服务提供方",
    "field.target_model": "被测模型",
    "field.target_api_key": "被测模型 API 密钥",
    "field.mode": "评测模式",
    "field.model_manual": "手动填写模型名",
    "field.model_select": "模型列表",
    "field.api_base_url": "API 基础地址",
    "field.api_key_env": "API 密钥环境变量名",
    "field.ollama_base_url": "Ollama 基础地址",
    "field.judge_provider": "裁判提供方",
    "field.judge_model": "裁判模型",
    "field.judge_api_key": "裁判 API 密钥",
    "field.judge_ollama_base_url": "裁判 Ollama 基础地址",
    "field.deepseek_base_url": "DeepSeek 基础地址",
    "field.deepseek_api_key_env": "DeepSeek 密钥环境变量名",
    "button.create_user": "创建用户",
    "button.save_user": "保存用户",
    "button.save_screenshot": "保存截图",
    "button.save_expression": "保存表达",
    "button.export": "导出",
    "button.start_evaluation": "开始评测",
    "button.refresh_models": "刷新模型列表",
    "button.view_data": "数据详情",
    "button.open": "打开",
    "button.delete": "删除",
    "option.select": "请选择...",
    "table.user": "用户",
    "table.note": "备注",
    "table.screenshots": "截图数",
    "table.expressions": "表达数",
    "table.actions": "操作",
    "table.id": "ID",
    "table.path": "路径",
    "table.system": "系统",
    "table.video": "视频",
    "table.source": "来源",
    "table.ai_model": "AI 模型",
    "table.gesture": "手势",
    "table.intent": "意图",
    "table.screenshot": "截图",
    "table.status": "状态",
    "table.created_at": "创建时间",
    "table.output_dir": "输出目录",
    "table.summary": "摘要",
    "table.duration": "耗时",
    "msg.user_created": "用户已创建。",
    "msg.user_updated": "用户已更新。",
    "msg.user_deleted": "用户已删除。",
    "msg.screenshot_created": "截图已创建。",
    "msg.screenshot_updated": "截图已更新。",
    "msg.screenshot_deleted": "截图已删除。",
    "msg.expression_created": "表达已创建。",
    "msg.expression_updated": "表达已更新。",
    "msg.expression_deleted": "表达已删除。",
    "msg.exported": "已导出 {count} 条记录。",
    "msg.questionnaire_saved": "问卷已保存。",
    "msg.evaluation_started": "评测已启动。",
    "error.bad_request": "请求无效",
    "error.server": "服务器错误",
    "collect.title": "采集数据",
    "collect.start": "开始采集",
    "collect.username": "用户名",
    "collect.sampling_mode": "抽样方式",
    "collect.random": "随机抽取",
    "collect.sequential": "顺序抽取",
    "collect.target_count": "本次采集截图数量",
    "collect.all": "全部",
    "collect.no_screenshots": "当前没有可用截图，请先添加截图再开始采集。",
    "collect.confirm_title": "确认已有用户",
    "collect.confirm_body": "该用户名已存在。请确认是否继续使用这个数据集用户。",
    "collect.confirm_use": "使用该用户",
    "collect.progress": "进度",
    "collect.record_hint": "请录制约 3 秒的手势视频，然后立刻填写动作描述和意图描述。",
    "collect.countdown": "{seconds} 秒后开始录制...",
    "collect.recording": "录制中...",
    "collect.start_recording": "开始录制",
    "collect.stop_recording": "停止录制",
    "collect.record_again": "重新录制",
    "collect.submit_item": "提交并继续",
    "collect.video_ready": "视频已录制，请填写下方描述。",
    "collect.video_required": "请先录制视频。",
    "collect.hand_required": "录制过程中没有检测到手。请让手部进入画面后重新录制。",
    "collect.original_video_notice": "系统只保存手部和背景的原始视频，屏幕上的 MediaPipe 点位不会被保存。",
    "collect.mediapipe_loading": "正在加载 MediaPipe 手部追踪...",
    "collect.mediapipe_ready": "MediaPipe 手部追踪已就绪。",
    "collect.mediapipe_error": "MediaPipe 加载失败，请检查资源模式或网络连接。",
    "collect.finished": "采集完成",
    "collect.finished_body": "本轮采集已完成。",
    "collect.back_home": "返回采集开始页",
    "video.missing": "视频文件不存在",
    "questionnaire.title": "首次问卷",
    "questionnaire.intro": "请填写这份简短问卷。每个用户只会出现一次。",
    "questionnaire.computer_use_frequency": "计算机使用频率",
    "questionnaire.vr_experience": "VR 使用经验",
    "questionnaire.gesture_device_experience": "触屏或手势设备经验",
    "questionnaire.dominant_hand": "惯用手",
    "questionnaire.submit": "提交问卷",
    "questionnaire.completed": "问卷已完成",
    "choice.daily": "每天",
    "choice.weekly": "每周",
    "choice.monthly": "每月",
    "choice.rarely": "很少",
    "choice.none": "无经验",
    "choice.beginner": "初级",
    "choice.intermediate": "中等",
    "choice.experienced": "经验丰富",
    "choice.left": "左手",
    "choice.right": "右手",
    "choice.both": "双手",
    "evaluate.title": "模型评测",
    "evaluate.start": "启动网页评测",
    "evaluate.history": "评测运行记录",
    "evaluate.empty": "还没有评测运行。",
    "evaluate.detail": "评测运行",
    "evaluate.no_records": "当前没有手势表达记录。请先新增或采集表达后再启动评测。",
    "evaluate.form_help": "评测会在后台执行，并将输出写入 runs/web_eval/。",
    "evaluate.logs": "输出文件",
    "evaluate.data_detail": "评测数据详情",
    "evaluate.report_missing": "详细报告尚未生成。",
    "evaluate.questionnaires": "调查问卷",
    "evaluate.key_warning": "API 密钥会以明文保存到本地 SQLite 的评测运行记录中。",
    "evaluate.models_help": "可以刷新模型列表；如果读取失败，也可以手动填写模型名。",
    "mode.single": "同步评测：一次输出手势描述和意图识别",
    "mode.two_stage": "两步评测：先描述手势，再结合截图识别意图",
    "mode.video_only": "无截图评测：仅根据视频识别意图",
    "mode.both": "同时运行两种模式",
    "mode.all": "运行全部模式",
    "status.queued": "排队中",
    "status.running": "运行中",
    "status.completed": "已完成",
    "status.failed": "失败",
}

TRANSLATIONS["en"].update(
    {
        "filter.all": "All",
        "filter.yes": "Yes",
        "filter.no": "No",
        "filter.apply": "Apply filters",
        "filter.reset": "Reset",
        "filter.default_latest": "Showing the latest 10 records by default.",
        "screenshots.manage": "Screenshot Management",
        "screenshots.upload": "Add Screenshot",
        "screenshots.assets": "Screenshot Assets",
        "screenshots.published": "Published for collection",
        "screenshots.private": "Private",
        "nav.imports": "Imports",
        "msg.imported": "Imported {count} records, skipped {skipped}.",
        "msg.package_uploaded": "Package uploaded.",
        "collect.review": "Review Submission",
        "collect.download_package": "Download package",
        "collect.upload_package": "Upload to administrator",
        "collect.upload_unavailable": "Administrator upload is not configured. Download the package and send it manually.",
        "imports.title": "Collection Package Import",
        "imports.upload": "Upload Package",
        "imports.preview": "Package Preview",
        "imports.merge": "Merge package",
        "imports.empty": "Upload a collection package zip to preview it before merging.",
        "imports.record_count": "Records",
        "imports.missing_screenshots": "Missing screenshots",
        "imports.duplicates": "Duplicate records",
        "imports.missing_videos": "Missing videos",
        "imports.ready": "Ready to merge",
        "field.package_file": "Collection package zip",
    }
)

TRANSLATIONS["zh"].update(
    {
        "nav.expressions": "手势数据管理",
        "user.add_expression": "为该用户新增手势数据",
        "user.no_expressions": "该用户还没有手势数据。",
        "screenshot.add_expression": "为该截图新增手势数据",
        "expressions.title": "手势数据管理",
        "expressions.list": "手势数据记录",
        "expressions.search": "查找记录",
        "expressions.empty": "还没有手势数据。",
        "expression.edit": "编辑手势数据",
        "button.save_expression": "保存手势数据",
        "button.add_record": "新增手势数据",
        "button.publish": "发布",
        "button.unpublish": "取消发布",
        "table.expressions": "手势数据数",
        "table.judged": "已评判",
        "table.success": "成功",
        "msg.expression_created": "手势数据已创建。",
        "msg.expression_updated": "手势数据已更新。",
        "msg.expression_deleted": "手势数据已删除。",
        "evaluate.no_records": "当前没有手势数据记录。请先新增或采集手势数据后再启动评测。",
        "evaluate.models_help": "请刷新模型列表，然后从列表中选择模型。",
        "filter.all": "全部",
        "filter.yes": "是",
        "filter.no": "否",
        "filter.apply": "筛选",
        "filter.reset": "重置",
        "filter.default_latest": "默认显示最新采集的 10 条。",
        "screenshots.manage": "截图管理",
        "screenshots.upload": "上传截图",
        "screenshots.assets": "截图资产",
        "screenshots.published": "已发布到采集端",
        "screenshots.private": "未发布",
    }
)


TRANSLATIONS["zh"].update(
    {
        "nav.imports": "采集包导入",
        "msg.imported": "已导入 {count} 条记录，跳过 {skipped} 条重复记录。",
        "msg.package_uploaded": "采集包已上传。",
        "collect.review": "提交前预览",
        "collect.download_package": "导出压缩包",
        "collect.upload_package": "上传到后台",
        "collect.upload_unavailable": "后台上传地址或 token 未配置，请导出压缩包后手动发送。",
        "imports.title": "采集包导入",
        "imports.upload": "上传采集包",
        "imports.preview": "采集包预览",
        "imports.merge": "合并采集包",
        "imports.empty": "上传采集包 zip 后，可先预览内容再合并。",
        "imports.record_count": "记录数",
        "imports.missing_screenshots": "缺失截图",
        "imports.duplicates": "重复记录",
        "imports.missing_videos": "缺失视频",
        "imports.ready": "可以合并",
        "field.package_file": "采集包 zip",
    }
)


def tr(lang: str, key: str, **kwargs: Any) -> str:
    lang = normalize_lang(lang)
    text = TRANSLATIONS[lang].get(key, TRANSLATIONS["en"].get(key, key))
    return text.format(**kwargs) if kwargs else text


def normalize_lang(lang: str | None) -> str:
    return lang if lang in LANGUAGES else "zh"


def page(title: str, body: str, message: str = "", lang: str = "zh", service_mode: str = "admin") -> bytes:
    lang = normalize_lang(lang)
    message_html = f'<p class="notice">{h(message_text(message, lang))}</p>' if message else ""
    admin_links = ""
    if service_mode == "admin":
        admin_links = f"""
      <a href="/">{h(tr(lang, "nav.users"))}</a>
      <a href="/screenshots">{h(tr(lang, "nav.screenshots"))}</a>
      <a href="/records">{h(tr(lang, "nav.expressions"))}</a>
      <a href="/imports">{h(tr(lang, "nav.imports"))}</a>
      <a href="/export">{h(tr(lang, "nav.export"))}</a>
      <a href="/evaluate">{h(tr(lang, "nav.evaluate"))}</a>
        """
    else:
        admin_links = f'<a href="/collect">{h(tr(lang, "nav.collect"))}</a>'
    html = f"""<!doctype html>
<html lang="{h(lang)}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{h(title)}</title>
  <style>
    :root {{
      color-scheme: light;
      --bg: #f6f7f9;
      --panel: #ffffff;
      --line: #d7dce2;
      --text: #17202a;
      --muted: #5d6875;
      --accent: #256f79;
      --danger: #a33030;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font-family: "Segoe UI", "Microsoft YaHei", Arial, sans-serif;
      font-size: 14px;
      line-height: 1.45;
    }}
    header {{
      background: #ffffff;
      border-bottom: 1px solid var(--line);
      padding: 14px 22px;
      position: sticky;
      top: 0;
      z-index: 1;
    }}
    nav {{ display: flex; gap: 14px; align-items: center; flex-wrap: wrap; }}
    nav a {{ color: var(--accent); text-decoration: none; font-weight: 600; }}
    nav .spacer {{ flex: 1 1 auto; }}
    main {{ max-width: 1440px; margin: 0 auto; padding: 22px; }}
    h1 {{ font-size: 24px; margin: 0 0 18px; }}
    h2 {{ font-size: 17px; margin: 0 0 12px; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 16px; }}
    .manager-grid {{ display: grid; grid-template-columns: minmax(320px, 420px) minmax(0, 1fr); gap: 16px; align-items: start; }}
    .wide-stack {{ display: grid; gap: 16px; }}
    .panel {{ background: var(--panel); border: 1px solid var(--line); border-radius: 8px; padding: 16px; margin-bottom: 16px; }}
    .toolbar {{ display: flex; justify-content: space-between; gap: 12px; align-items: center; flex-wrap: wrap; margin-bottom: 14px; }}
    .filters {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 10px; align-items: end; }}
    .table-scroll {{ overflow-x: auto; }}
    .wide-table {{ min-width: 1080px; }}
    .badge {{ display: inline-flex; align-items: center; border: 1px solid var(--line); border-radius: 999px; padding: 2px 8px; font-size: 12px; color: var(--muted); background: #f8fafb; }}
    .badge.ok {{ border-color: #9fd0bd; color: #0f6a45; background: #edf8f2; }}
    .badge.warn {{ border-color: #e0c785; color: #7a5a00; background: #fff8df; }}
    table {{ width: 100%; border-collapse: collapse; background: var(--panel); }}
    th, td {{ border-bottom: 1px solid var(--line); padding: 9px 8px; text-align: left; vertical-align: top; }}
    th {{ font-size: 12px; color: var(--muted); text-transform: uppercase; }}
    input, textarea, select {{ width: 100%; padding: 8px; border: 1px solid var(--line); border-radius: 6px; font: inherit; background: #fff; }}
    textarea {{ min-height: 72px; resize: vertical; }}
    label {{ display: block; font-size: 12px; color: var(--muted); margin-bottom: 5px; }}
    .field {{ margin-bottom: 10px; }}
    .actions {{ display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }}
    button, .button {{ border: 1px solid var(--accent); background: var(--accent); color: #fff; border-radius: 6px; padding: 7px 10px; font: inherit; text-decoration: none; cursor: pointer; display: inline-block; }}
    .secondary {{ background: #fff; color: var(--accent); }}
    .danger {{ background: var(--danger); border-color: var(--danger); }}
    .muted {{ color: var(--muted); }}
    .notice {{ background: #eaf5f2; border: 1px solid #b7d8d0; padding: 10px 12px; border-radius: 8px; }}
    .thumb {{ max-width: 220px; max-height: 140px; border: 1px solid var(--line); border-radius: 6px; display: block; cursor: zoom-in; background: #fff; }}
    .record-thumb {{ max-width: 150px; max-height: 92px; }}
    .collect-layout {{ display: grid; grid-template-columns: minmax(0, 1fr) 220px; gap: 16px; align-items: start; }}
    .collect-screenshot-stage, .collect-camera-stage {{ position: relative; width: 100%; background: #111; border-radius: 8px; overflow: hidden; }}
    .collect-screenshot-stage img, .collect-camera-stage video {{ width: 100%; display: block; background: #111; }}
    .collect-camera-panel {{ max-width: 220px; }}
    .collect-camera-panel .actions {{ margin-top: 10px; }}
    .progress-stack {{ display: grid; gap: 8px; min-width: 210px; }}
    .progress-row {{ display: grid; gap: 4px; }}
    .progress-label {{ display: flex; justify-content: space-between; gap: 10px; color: var(--muted); font-size: 12px; }}
    progress {{ width: 100%; height: 12px; accent-color: var(--accent); }}
    .lightbox {{ position: fixed; inset: 0; background: rgba(17, 24, 39, 0.85); display: none; align-items: center; justify-content: center; padding: 24px; z-index: 999; }}
    .lightbox img {{ max-width: 92vw; max-height: 92vh; border-radius: 10px; box-shadow: 0 12px 32px rgba(0,0,0,0.4); background: #111; }}
    code {{ background: #eef1f4; padding: 2px 4px; border-radius: 4px; }}
    .inline-form {{ display: inline; }}
    .stack {{ display: grid; gap: 10px; }}
    .model-select {{ min-height: 110px; }}
    .toggle-row {{ display: flex; flex-wrap: wrap; gap: 10px; }}
    .toggle-choice {{ display: inline-grid; grid-template-columns: 44px minmax(0, 1fr); gap: 8px; align-items: center; color: var(--text); }}
    .toggle-choice input {{ position: absolute; opacity: 0; pointer-events: none; }}
    .toggle-slider {{ width: 44px; height: 26px; border-radius: 999px; background: #c8ced6; position: relative; transition: background .18s ease; }}
    .toggle-slider::after {{ content: ""; position: absolute; width: 22px; height: 22px; left: 2px; top: 2px; border-radius: 50%; background: #fff; box-shadow: 0 1px 3px rgba(0,0,0,.2); transition: transform .18s ease; }}
    .toggle-choice input:checked + .toggle-slider {{ background: #34c759; }}
    .toggle-choice input:checked + .toggle-slider::after {{ transform: translateX(18px); }}
    .language-switch {{ display: flex; gap: 8px; align-items: center; }}
    .language-switch a.active {{ color: var(--text); cursor: default; }}
    @media (max-width: 760px) {{
      .collect-layout {{ grid-template-columns: 1fr; }}
      .collect-camera-panel {{ max-width: 260px; }}
      .manager-grid {{ grid-template-columns: 1fr; }}
    }}
  </style>
</head>
<body>
  <header>
    <nav>
      <strong>{h(tr(lang, "app.title"))}</strong>
      {admin_links}
      <span class="spacer"></span>
      <span class="language-switch">
        <a class="{active(lang, 'zh')}" data-lang-switch="zh" href="?lang=zh">{h(tr(lang, "lang.zh"))}</a>
        <a class="{active(lang, 'en')}" data-lang-switch="en" href="?lang=en">{h(tr(lang, "lang.en"))}</a>
      </span>
    </nav>
  </header>
  <main>
    {message_html}
    {body}
  </main>
  <div class="lightbox" id="lightbox" role="dialog" aria-modal="true">
    <img id="lightbox-image" alt="preview">
  </div>
  <script>
    for (const link of document.querySelectorAll('[data-lang-switch]')) {{
      const url = new URL(window.location.href);
      url.searchParams.set('lang', link.dataset.langSwitch);
      link.href = url.pathname + url.search + url.hash;
    }}
    const lightbox = document.getElementById('lightbox');
    const lightboxImage = document.getElementById('lightbox-image');
    document.addEventListener('click', event => {{
      const target = event.target;
      if (target instanceof HTMLImageElement && target.classList.contains('thumb')) {{
        lightboxImage.src = target.src;
        lightbox.style.display = 'flex';
      }} else if (target === lightbox) {{
        lightbox.style.display = 'none';
        lightboxImage.removeAttribute('src');
      }}
    }});
    function renderProgress(container, progress) {{
      const models = progress && progress.models ? progress.models : {{}};
      const entries = Object.values(models);
      if (!entries.length) return;
      container.innerHTML = '';
      for (const entry of entries) {{
        const row = document.createElement('div');
        row.className = 'progress-row';
        const label = document.createElement('div');
        label.className = 'progress-label';
        const name = document.createElement('span');
        name.textContent = `${{entry.provider || ''}}/${{entry.model || ''}}`;
        const status = document.createElement('span');
        status.textContent = `${{entry.status || ''}} ${{entry.percent || 0}}%`;
        label.appendChild(name);
        label.appendChild(status);
        const bar = document.createElement('progress');
        bar.max = Number(entry.total || 0) || 100;
        bar.value = Number(entry.completed || 0);
        row.appendChild(label);
        row.appendChild(bar);
        if (entry.error) {{
          const error = document.createElement('span');
          error.className = 'muted';
          error.textContent = entry.error;
          row.appendChild(error);
        }}
        container.appendChild(row);
      }}
    }}
    function startEvaluationProgressPolling() {{
      const containers = Array.from(document.querySelectorAll('[data-eval-progress]'));
      if (!containers.length) return;
      const refresh = async () => {{
        let keepPolling = false;
        for (const container of containers) {{
          const runId = container.dataset.runId;
          if (!runId) continue;
          try {{
            const response = await fetch(`/evaluate/runs/${{runId}}/status`);
            const payload = await response.json();
            renderProgress(container, (payload.summary || {{}}).progress);
            if (payload.status === 'queued' || payload.status === 'running') keepPolling = true;
          }} catch (error) {{
            console.error(error);
          }}
        }}
        if (keepPolling) window.setTimeout(refresh, 1500);
      }};
      refresh();
    }}
  </script>
</body>
</html>
"""
    return html.encode("utf-8")


def home(users: list[dict[str, Any]], message: str = "", lang: str = "zh") -> bytes:
    rows = "".join(
        f"""<tr>
          <td><a href="/users/{u['user_id']}">{h(u['display_name'])}</a><br><code>{h(u['user_id'])}</code></td>
          <td>{h(u['source_note'])}</td>
          <td>{u['screenshot_count']}</td>
          <td>{u['record_count']}</td>
          <td>{actions_edit_delete('/users', u['user_id'], lang)}</td>
        </tr>"""
        for u in users
    )
    body = f"""
    <h1>{h(tr(lang, "users.title"))}</h1>
    <div class="grid">
      <section class="panel">
        <h2>{h(tr(lang, "users.add"))}</h2>
        <form method="post" action="/users/create">
          {input_field('display_name', tr(lang, 'field.display_name'), required=True)}
          {textarea_field('source_note', tr(lang, 'field.source_note'))}
          <button type="submit">{h(tr(lang, "button.create_user"))}</button>
        </form>
      </section>
      <section class="panel">
        <h2>{h(tr(lang, "users.list"))}</h2>
        <table>
          <thead><tr><th>{h(tr(lang, "table.user"))}</th><th>{h(tr(lang, "table.note"))}</th><th>{h(tr(lang, "table.screenshots"))}</th><th>{h(tr(lang, "table.expressions"))}</th><th>{h(tr(lang, "table.actions"))}</th></tr></thead>
          <tbody>{rows or empty_row(5, tr(lang, "users.empty"))}</tbody>
        </table>
      </section>
    </div>
    """
    return page(tr(lang, "users.title"), body, message, lang)


def user_detail(user: dict[str, Any], groups: list[dict[str, Any]], screenshots: list[dict[str, Any]], message: str = "", lang: str = "zh") -> bytes:
    group_html = ""
    questionnaire = tr(lang, "questionnaire.completed") if int(user.get("questionnaire_completed", 0)) else "-"
    for group in groups:
        record_rows = "".join(record_row(record, lang) for record in group["records"])
        group_html += f"""
        <section class="panel">
          <h2><a href="/screenshots/{group['screenshot_id']}">{h(group['screenshot_id'])}</a></h2>
          {screenshot_preview(group, lang)}
          <table>
            <thead><tr><th>{h(tr(lang, "table.video"))}</th><th>{h(tr(lang, "table.gesture"))}</th><th>{h(tr(lang, "table.intent"))}</th><th>{h(tr(lang, "field.notes"))}</th><th>{h(tr(lang, "table.actions"))}</th></tr></thead>
            <tbody>{record_rows}</tbody>
          </table>
        </section>
        """
    body = f"""
    <h1>{h(user['display_name'])}</h1>
    <p class="muted"><code>{h(user['user_id'])}</code> {h(user['source_note'])} · {h(tr(lang, "questionnaire.title"))}: {h(questionnaire)}</p>
    <section class="panel">
      <h2>{h(tr(lang, "user.edit"))}</h2>
      <form method="post" action="/users/{user['user_id']}/update">
        {input_field('display_name', tr(lang, 'field.display_name'), user['display_name'], required=True)}
        {textarea_field('source_note', tr(lang, 'field.source_note'), user['source_note'])}
        <button type="submit">{h(tr(lang, "button.save_user"))}</button>
      </form>
    </section>
    {group_html or f'<section class="panel muted">{h(tr(lang, "user.no_expressions"))}</section>'}
    """
    return page(user["display_name"], body, message, lang)


def screenshots_page(screenshots: list[dict[str, Any]], message: str = "", lang: str = "zh") -> bytes:
    rows = "".join(
        f"""<tr>
          <td><a href="/screenshots/{s['screenshot_id']}">{h(s['screenshot_id'])}</a><br>{screenshot_preview(s, lang)}</td>
          <td>{h(s.get('system_os', ''))}</td>
          <td>{'✓' if int(s.get('collection_enabled', 0)) else '-'}</td>
          <td>{h(screenshot_source_label(s, lang))}</td>
          <td>{h(screenshot_ai_model_label(s, lang))}</td>
          <td>{s['record_count']}</td>
          <td>{actions_edit_delete('/screenshots', s['screenshot_id'], lang)}</td>
        </tr>"""
        for s in screenshots
    )
    body = f"""
    <h1>{h(tr(lang, "screenshots.title"))}</h1>
    <div class="grid">
      <section class="panel">
        <h2>{h(tr(lang, "screenshots.add"))}</h2>
        {screenshot_form('/screenshots/create', lang=lang)}
      </section>
      <section class="panel">
        <h2>{h(tr(lang, "screenshots.list"))}</h2>
        <table>
          <thead><tr><th>{h(tr(lang, "table.id"))}</th><th>{h(tr(lang, "table.system"))}</th><th>{h(tr(lang, "nav.collect"))}</th><th>{h(tr(lang, "table.source"))}</th><th>{h(tr(lang, "table.ai_model"))}</th><th>{h(tr(lang, "table.expressions"))}</th><th>{h(tr(lang, "table.actions"))}</th></tr></thead>
          <tbody>{rows or empty_row(7, tr(lang, "screenshots.empty"))}</tbody>
        </table>
      </section>
    </div>
    """
    return page(tr(lang, "screenshots.title"), body, message, lang)


def collection_badge(screenshot: dict[str, Any], lang: str) -> str:
    if int(screenshot.get("collection_enabled", 0)):
        return f'<span class="badge ok">{h(tr(lang, "screenshots.published"))}</span>'
    return f'<span class="badge">{h(tr(lang, "screenshots.private"))}</span>'


def screenshot_collection_button(screenshot: dict[str, Any], lang: str) -> str:
    enabled = int(screenshot.get("collection_enabled", 0))
    next_value = "0" if enabled else "1"
    label = tr(lang, "button.unpublish") if enabled else tr(lang, "button.publish")
    return (
        f'<form class="inline-form" method="post" action="/screenshots/{h(screenshot["screenshot_id"])}/toggle-collection">'
        f'<input type="hidden" name="collection_enabled" value="{next_value}">'
        f'<button type="submit" class="secondary">{h(label)}</button></form>'
    )


def screenshots_page(screenshots: list[dict[str, Any]], message: str = "", lang: str = "zh") -> bytes:
    rows = "".join(
        f"""<tr>
          <td><a href="/screenshots/{s['screenshot_id']}">{h(s['screenshot_id'])}</a><br>{screenshot_preview(s, lang)}</td>
          <td>{h(s.get('system_os', ''))}</td>
          <td>{collection_badge(s, lang)}</td>
          <td>{h(screenshot_source_label(s, lang))}</td>
          <td>{h(screenshot_ai_model_label(s, lang))}</td>
          <td>{s['record_count']}</td>
          <td><div class="actions">{screenshot_collection_button(s, lang)}{actions_edit_delete('/screenshots', s['screenshot_id'], lang)}</div></td>
        </tr>"""
        for s in screenshots
    )
    body = f"""
    <div class="toolbar">
      <h1>{h(tr(lang, "screenshots.manage"))}</h1>
      <a class="button secondary" href="#screenshot-upload">{h(tr(lang, "screenshots.upload"))}</a>
    </div>
    <div class="manager-grid">
      <section class="panel" id="screenshot-upload">
        <h2>{h(tr(lang, "screenshots.upload"))}</h2>
        {screenshot_form('/screenshots/create', lang=lang)}
      </section>
      <section class="panel">
        <h2>{h(tr(lang, "screenshots.assets"))}</h2>
        <div class="table-scroll"><table class="wide-table">
          <thead><tr><th>{h(tr(lang, "table.id"))}</th><th>{h(tr(lang, "table.system"))}</th><th>{h(tr(lang, "nav.collect"))}</th><th>{h(tr(lang, "table.source"))}</th><th>{h(tr(lang, "table.ai_model"))}</th><th>{h(tr(lang, "table.expressions"))}</th><th>{h(tr(lang, "table.actions"))}</th></tr></thead>
          <tbody>{rows or empty_row(7, tr(lang, "screenshots.empty"))}</tbody>
        </table></div>
      </section>
    </div>
    """
    return page(tr(lang, "screenshots.title"), body, message, lang)


def screenshot_detail(
    screenshot: dict[str, Any],
    records: list[dict[str, Any]],
    users: list[dict[str, Any]],
    message: str = "",
    lang: str = "zh",
) -> bytes:
    rows = "".join(
        f"""<tr>
          <td><a href="/users/{r['user_id']}">{h(r['display_name'])}</a><br><code>{h(r['user_id'])}</code></td>
          <td>{video_preview(r, lang)}</td>
          <td>{h(r['self_gesture_description'])}</td>
          <td>{h(r['self_intent_description'])}</td>
          <td>{actions_edit_delete('/records', r['record_id'], lang)}</td>
        </tr>"""
        for r in records
    )
    body = f"""
    <h1>{h(tr(lang, "screenshot.title"))} {h(screenshot['screenshot_id'])}</h1>
    <div class="grid">
      <section class="panel stack">
        <h2>{h(tr(lang, "screenshot.preview"))}</h2>
        {screenshot_preview(screenshot, lang)}
        <p class="muted">{h(tr(lang, "table.system"))}: {h(screenshot.get('system_os', ''))}</p>
        <p class="muted">{h(tr(lang, "table.source"))}: {h(screenshot_source_label(screenshot, lang))}</p>
        <p class="muted">{h(tr(lang, "table.ai_model"))}: {h(screenshot_ai_model_label(screenshot, lang))}</p>
      </section>
      <section class="panel">
        <h2>{h(tr(lang, "screenshot.edit"))}</h2>
        {screenshot_form(f"/screenshots/{screenshot['screenshot_id']}/update", screenshot, lang)}
      </section>
    </div>
    <section class="panel">
      <h2>{h(tr(lang, "expressions.title"))}</h2>
      <table>
        <thead><tr><th>{h(tr(lang, "table.user"))}</th><th>{h(tr(lang, "table.video"))}</th><th>{h(tr(lang, "table.gesture"))}</th><th>{h(tr(lang, "table.intent"))}</th><th>{h(tr(lang, "table.actions"))}</th></tr></thead>
        <tbody>{rows or empty_row(5, tr(lang, "expressions.empty"))}</tbody>
      </table>
    </section>
    """
    return page(tr(lang, "screenshot.title"), body, message, lang)


def records_page(
  records: list[dict[str, Any]],
  users: list[dict[str, Any]],
  screenshots: list[dict[str, Any]],
  filters: dict[str, str] | None = None,
  message: str = "",
  lang: str = "zh",
) -> bytes:
    rows = "".join(record_row(record, lang, include_user=True, include_screenshot=True) for record in records)
    body = f"""
    <h1>{h(tr(lang, "expressions.title"))}</h1>
    <section class="panel">
      <h2>{h(tr(lang, "expressions.list"))}</h2>
      <div class="field">
        <label for="record-search">{h(tr(lang, "expressions.search"))}</label>
        <input id="record-search" type="search">
      </div>
      <table id="records-table">
        <thead><tr><th>{h(tr(lang, "table.user"))}</th><th>{h(tr(lang, "table.screenshot"))}</th><th>{h(tr(lang, "table.video"))}</th><th>{h(tr(lang, "table.gesture"))}</th><th>{h(tr(lang, "table.intent"))}</th><th>{h(tr(lang, "table.actions"))}</th></tr></thead>
        <tbody>{rows or empty_row(6, tr(lang, "expressions.empty"))}</tbody>
      </table>
    </section>
    <script>
    const recordSearch = document.getElementById('record-search');
    const recordRows = Array.from(document.querySelectorAll('#records-table tbody tr'));
    recordSearch.addEventListener('input', () => {{
      const term = recordSearch.value.trim().toLowerCase();
      for (const row of recordRows) {{
        row.style.display = row.textContent.toLowerCase().includes(term) ? '' : 'none';
      }}
    }});
    </script>
    """
    return page(tr(lang, "expressions.title"), body, message, lang)


def records_page(
  records: list[dict[str, Any]],
  users: list[dict[str, Any]],
  screenshots: list[dict[str, Any]],
  filters: dict[str, str] | None = None,
  message: str = "",
  lang: str = "zh",
) -> bytes:
    filters = filters or {}
    rows = "".join(record_row(record, lang, include_user=True, include_screenshot=True) for record in records)
    default_note = "" if any(filters.values()) else f'<p class="muted">{h(tr(lang, "filter.default_latest"))}</p>'
    body = f"""
    <div class="toolbar">
      <h1>{h(tr(lang, "expressions.title"))}</h1>
      <a class="button" href="/records/new">{h(tr(lang, "button.add_record"))}</a>
    </div>
    <section class="panel">
      <form method="get" action="/records" class="filters">
        <div class="field"><label for="record-search">{h(tr(lang, 'expressions.search'))}</label><input id="record-search" name="q" type="search" value="{h(filters.get('q', ''))}"></div>
        {user_filter_select(users, filters.get('user_id', ''), lang)}
        {screenshot_filter_select(screenshots, filters.get('screenshot_id', ''), lang)}
        {boolean_filter_select('judged', tr(lang, 'table.judged'), filters.get('judged', ''), lang)}
        {boolean_filter_select('success', tr(lang, 'table.success'), filters.get('success', ''), lang)}
        <div class="field"><label>&nbsp;</label><div class="actions"><button type="submit">{h(tr(lang, "filter.apply"))}</button><a class="button secondary" href="/records">{h(tr(lang, "filter.reset"))}</a></div></div>
      </form>
      {default_note}
    </section>
    <section class="panel">
      <h2>{h(tr(lang, "expressions.list"))}</h2>
      <div class="table-scroll"><table id="records-table" class="wide-table">
        <thead><tr><th>{h(tr(lang, "table.user"))}</th><th>{h(tr(lang, "table.screenshot"))}</th><th>{h(tr(lang, "table.video"))}</th><th>{h(tr(lang, "table.gesture"))}</th><th>{h(tr(lang, "table.intent"))}</th><th>{h(tr(lang, "table.status"))}</th><th>{h(tr(lang, "table.actions"))}</th></tr></thead>
        <tbody>{rows or empty_row(7, tr(lang, "expressions.empty"))}</tbody>
      </table></div>
    </section>
    <script>
    const recordSearch = document.getElementById('record-search');
    const recordRows = Array.from(document.querySelectorAll('#records-table tbody tr'));
    if (recordSearch) recordSearch.addEventListener('input', () => {{
      const term = recordSearch.value.trim().toLowerCase();
      for (const row of recordRows) {{
        row.style.display = row.textContent.toLowerCase().includes(term) ? '' : 'none';
      }}
    }});
    </script>
    """
    return page(tr(lang, "expressions.title"), body, message, lang)


def record_new_page(users: list[dict[str, Any]], screenshots: list[dict[str, Any]], message: str = "", lang: str = "zh") -> bytes:
    body = f"""
    <h1>{h(tr(lang, "button.add_record"))}</h1>
    <section class="panel">
      {record_form("/records/create", users=users, screenshots=screenshots, lang=lang)}
    </section>
    """
    return page(tr(lang, "button.add_record"), body, message, lang)


def record_edit_page(record: dict[str, Any], users: list[dict[str, Any]], screenshots: list[dict[str, Any]], message: str = "", lang: str = "zh") -> bytes:
    body = f"""
    <h1>{h(tr(lang, "expression.edit"))}</h1>
    <section class="panel">
      {record_edit_form(f"/records/{record['record_id']}/update", users=users, screenshots=screenshots, record=record, lang=lang)}
    </section>
    """
    return page(tr(lang, "expression.edit"), body, message, lang)


def export_page(default_output: str, message: str = "", lang: str = "zh") -> bytes:
    body = f"""
    <h1>{h(tr(lang, "export.title"))}</h1>
    <section class="panel">
      <form method="post" action="/export">
        {input_field('output_path', tr(lang, 'field.output_path'), default_output, required=True)}
        <button type="submit">{h(tr(lang, "button.export"))}</button>
      </form>
    </section>
    """
    return page(tr(lang, "export.title"), body, message, lang)


def imports_page(import_id: str = "", inspection: dict[str, Any] | None = None, message: str = "", lang: str = "zh") -> bytes:
    preview_html = f'<p class="muted">{h(tr(lang, "imports.empty"))}</p>'
    if inspection:
        errors = inspection.get("errors") or []
        error_html = "".join(f"<li>{h(error)}</li>" for error in errors)
        ready = bool(inspection.get("ok"))
        merge_form = (
            f"""
            <form method="post" action="/imports/merge">
              <input type="hidden" name="import_id" value="{h(import_id)}">
              <button type="submit">{h(tr(lang, "imports.merge"))}</button>
            </form>
            """
            if ready and import_id
            else ""
        )
        preview_html = f"""
        <table>
          <tbody>
            <tr><th>{h(tr(lang, "table.id"))}</th><td><code>{h(inspection.get('package_id', ''))}</code></td></tr>
            <tr><th>Session</th><td><code>{h(inspection.get('session_id', ''))}</code></td></tr>
            <tr><th>{h(tr(lang, "table.user"))}</th><td>{h((inspection.get('user') or {}).get('display_name', ''))}<br><code>{h((inspection.get('user') or {}).get('user_id', ''))}</code></td></tr>
            <tr><th>{h(tr(lang, "imports.record_count"))}</th><td>{h(inspection.get('record_count', 0))}</td></tr>
            <tr><th>{h(tr(lang, "imports.missing_screenshots"))}</th><td>{h(', '.join(inspection.get('missing_screenshots', [])) or '-')}</td></tr>
            <tr><th>{h(tr(lang, "imports.duplicates"))}</th><td>{h(', '.join(inspection.get('duplicate_records', [])) or '-')}</td></tr>
            <tr><th>{h(tr(lang, "imports.missing_videos"))}</th><td>{h(', '.join(inspection.get('missing_videos', [])) or '-')}</td></tr>
            <tr><th>{h(tr(lang, "imports.ready"))}</th><td>{h(tr(lang, "filter.yes" if ready else "filter.no"))}</td></tr>
          </tbody>
        </table>
        {f'<ul class="notice">{error_html}</ul>' if error_html else ''}
        {merge_form}
        """
    body = f"""
    <h1>{h(tr(lang, "imports.title"))}</h1>
    <div class="manager-grid">
      <section class="panel">
        <h2>{h(tr(lang, "imports.upload"))}</h2>
        <form method="post" action="/imports/preview" enctype="multipart/form-data">
          <div class="field"><label for="package-file">{h(tr(lang, "field.package_file"))}</label><input id="package-file" name="package_file" type="file" accept=".zip,application/zip" required></div>
          <button type="submit">{h(tr(lang, "imports.preview"))}</button>
        </form>
      </section>
      <section class="panel">
        <h2>{h(tr(lang, "imports.preview"))}</h2>
        {preview_html}
      </section>
    </div>
    """
    return page(tr(lang, "imports.title"), body, message, lang)


def evaluate_page(runs: list[dict[str, Any]], record_count: int, message: str = "", lang: str = "zh") -> bytes:
    disabled = " disabled" if record_count <= 0 else ""
    warning = f'<p class="notice">{h(tr(lang, "evaluate.no_records"))}</p>' if record_count <= 0 else ""
    rows = "".join(evaluation_run_row(run, lang) for run in runs)
    provider_options = provider_choices(include_mock=True)
    mode_options = [
        ("single", tr(lang, "mode.single")),
        ("two_stage", tr(lang, "mode.two_stage")),
        ("video_only", tr(lang, "mode.video_only")),
    ]
    browser_config = json.dumps(provider_config_for_browser(), ensure_ascii=False)
    body = f"""
    <h1>{h(tr(lang, "evaluate.title"))}</h1>
    {warning}
    <div class="grid">
      <section class="panel">
        <h2>{h(tr(lang, "evaluate.start"))}</h2>
        <p class="muted">{h(tr(lang, "evaluate.form_help"))}</p>
        <p class="notice">{h(tr(lang, "evaluate.key_warning"))}</p>
        <form method="post" action="/evaluate/start">
          {select_static('provider', tr(lang, 'field.provider'), provider_options, 'mock', required=True)}
          {api_key_field('target_api_key', tr(lang, 'field.target_api_key'), section='target')}
          {input_field('ollama_base_url', tr(lang, 'field.ollama_base_url'), DEFAULT_OLLAMA_BASE_URL)}
          {target_models_field('target_models', tr(lang, 'field.target_model'), 'mock-vlm', lang)}
          {checkbox_group('modes', tr(lang, 'field.mode'), mode_options, selected=['single', 'two_stage', 'video_only'])}
          {select_static('judge_provider', tr(lang, 'field.judge_provider'), provider_options, 'mock', required=True)}
          {api_key_field('judge_api_key', tr(lang, 'field.judge_api_key'), section='judge')}
          {input_field('judge_ollama_base_url', tr(lang, 'field.judge_ollama_base_url'), DEFAULT_OLLAMA_BASE_URL)}
          {model_input('judge_model', tr(lang, 'field.judge_model'), 'mock-judge', lang, prefix='judge')}
          <button type="submit"{disabled}>{h(tr(lang, "button.start_evaluation"))}</button>
        </form>
      </section>
      <section class="panel">
        <h2>{h(tr(lang, "evaluate.history"))}</h2>
        <table>
          <thead><tr><th>{h(tr(lang, "table.id"))}</th><th>{h(tr(lang, "table.status"))}</th><th>{h(tr(lang, "field.provider"))}</th><th>{h(tr(lang, "field.mode"))}</th><th>{h(tr(lang, "table.created_at"))}</th><th>{h(tr(lang, "table.actions"))}</th></tr></thead>
          <tbody>{rows or empty_row(6, tr(lang, "evaluate.empty"))}</tbody>
        </table>
      </section>
    </div>
    <script>
    const providerConfig = {browser_config};
    const modelHelp = {tr(lang, "evaluate.models_help")!r};
    function isHosted(provider) {{
      return Object.prototype.hasOwnProperty.call(providerConfig.hosted, provider);
    }}
    function current(section, name) {{
      return document.querySelector(section === 'target' ? `[name="${{name}}"]` : `[name="judge_${{name}}"]`);
    }}
    function setVisible(element, visible) {{
      if (element) element.closest('.field').style.display = visible ? '' : 'none';
    }}
    function syncSection(section, forceDefault = false) {{
      const provider = current(section, 'provider').value;
      const apiKey = section === 'target' ? document.querySelector('[name="target_api_key"]') : document.querySelector('[name="judge_api_key"]');
      const ollama = section === 'target' ? document.querySelector('[name="ollama_base_url"]') : document.querySelector('[name="judge_ollama_base_url"]');
      const model = section === 'target' ? document.querySelector('[name="target_models"]') : document.querySelector('[name="judge_model"]');
      setVisible(apiKey, isHosted(provider));
      setVisible(ollama, provider === 'ollama');
      if (model && (forceDefault || !model.value)) model.value = providerConfig.defaults[provider] || '';
    }}
    function selectedModelsFromText() {{
      const text = document.querySelector('[name="target_models"]').value;
      return new Set(text.split(/[\\n,;]+/).map(value => value.trim()).filter(Boolean));
    }}
    function setTargetModels(models) {{
      document.querySelector('[name="target_models"]').value = Array.from(new Set(models.filter(Boolean))).join('\\n');
    }}
    function renderTargetModelChoices(models) {{
      const wrap = document.getElementById('target-model-choices');
      const selected = selectedModelsFromText();
      wrap.innerHTML = '';
      for (const name of models) {{
        const id = 'target-model-choice-' + btoa(unescape(encodeURIComponent(name))).replace(/=+$/, '');
        const label = document.createElement('label');
        label.className = 'inline-choice';
        label.htmlFor = id;
        const checkbox = document.createElement('input');
        checkbox.type = 'checkbox';
        checkbox.id = id;
        checkbox.value = name;
        checkbox.checked = selected.has(name);
        checkbox.addEventListener('change', () => {{
          const current = selectedModelsFromText();
          if (checkbox.checked) current.add(name); else current.delete(name);
          setTargetModels(Array.from(current));
        }});
        label.appendChild(checkbox);
        label.appendChild(document.createTextNode(' ' + name));
        wrap.appendChild(label);
      }}
    }}
    async function refreshModels(section) {{
      const provider = current(section, 'provider').value;
      const modelInput = section === 'target' ? document.querySelector('[name="target_models"]') : document.querySelector('[name="judge_model"]');
      const status = document.getElementById(section + '-model-status');
      const apiKey = section === 'target' ? document.querySelector('[name="target_api_key"]').value : document.querySelector('[name="judge_api_key"]').value;
      const ollama = section === 'target' ? document.querySelector('[name="ollama_base_url"]').value : document.querySelector('[name="judge_ollama_base_url"]').value;
      const params = new URLSearchParams({{ provider, api_key: apiKey, ollama_base_url: ollama }});
      status.textContent = modelHelp;
      const response = await fetch('/evaluate/models?' + params.toString());
      const payload = await response.json();
      if (payload.ok && payload.models.length) {{
        if (section === 'target') {{
          renderTargetModelChoices(payload.models);
          if (!modelInput.value) setTargetModels([payload.models[0]]);
        }} else {{
          const datalist = document.getElementById('judge-model-options');
          datalist.innerHTML = '';
          for (const name of payload.models) {{
          const option = document.createElement('option');
          option.value = name;
            datalist.appendChild(option);
          }}
          if (!modelInput.value) modelInput.value = payload.models[0];
        }}
        status.textContent = '';
      }} else {{
        status.textContent = payload.error || modelHelp;
      }}
    }}
    function restorePersistedInputs() {{
      for (const element of document.querySelectorAll('[data-persist-key]')) {{
        const value = localStorage.getItem(element.dataset.persistKey);
        if (value !== null) element.value = value;
        element.addEventListener('input', () => localStorage.setItem(element.dataset.persistKey, element.value));
        element.addEventListener('change', () => localStorage.setItem(element.dataset.persistKey, element.value));
      }}
    }}
    restorePersistedInputs();
    for (const section of ['target', 'judge']) {{
      current(section, 'provider').addEventListener('change', () => syncSection(section, true));
      document.getElementById(section + '-refresh-models').addEventListener('click', () => refreshModels(section));
      syncSection(section);
    }}
    startEvaluationProgressPolling();
    </script>
    """
    return page(tr(lang, "evaluate.title"), body, message, lang)


def model_select_field(name: str, label: str, value: str, lang: str, *, prefix: str, multiple: bool = False) -> str:
    multiple_attr = " multiple" if multiple else ""
    selected_attr = " selected" if value else ""
    option = f'<option value="{h(value)}"{selected_attr}>{h(value)}</option>' if value else ""
    return f"""
    <div class="field">
      <label for="{h(name)}">{h(label)}</label>
      <div class="actions">
        <button type="button" class="secondary" id="{h(prefix)}-refresh-models">{h(tr(lang, "button.refresh_models"))}</button>
      </div>
      <select id="{h(name)}" name="{h(name)}" class="model-select" required{multiple_attr} data-persist-key="gesture_eval.{h(name)}">{option}</select>
      <div id="{h(prefix)}-model-choices" class="actions"></div>
      <p id="{h(prefix)}-model-status" class="muted">{h(tr(lang, "evaluate.models_help"))}</p>
    </div>
    """


def toggle_group(name: str, label: str, choices: list[tuple[str, str]], selected: list[str]) -> str:
    inputs = []
    for value, text in choices:
        checked = " checked" if value in selected else ""
        element_id = f"{name}-{value}"
        inputs.append(
            f'<label class="toggle-choice" for="{h(element_id)}">'
            f'<input id="{h(element_id)}" name="{h(name)}" type="checkbox" value="{h(value)}"{checked}>'
            f'<span class="toggle-slider"></span><span>{h(text)}</span></label>'
        )
    return f'<div class="field"><label>{h(label)}</label><div class="toggle-row">{"".join(inputs)}</div></div>'


def evaluate_page(runs: list[dict[str, Any]], record_count: int, message: str = "", lang: str = "zh") -> bytes:
    disabled = " disabled" if record_count <= 0 else ""
    warning = f'<p class="notice">{h(tr(lang, "evaluate.no_records"))}</p>' if record_count <= 0 else ""
    rows = "".join(evaluation_run_row(run, lang) for run in runs)
    provider_options = provider_choices(include_mock=True)
    mode_options = [
        ("single", tr(lang, "mode.single")),
        ("two_stage", tr(lang, "mode.two_stage")),
        ("video_only", tr(lang, "mode.video_only")),
    ]
    browser_config = json.dumps(provider_config_for_browser(), ensure_ascii=False)
    body = f"""
    <h1>{h(tr(lang, "evaluate.title"))}</h1>
    {warning}
    <div class="wide-stack">
      <section class="panel">
        <h2>{h(tr(lang, "evaluate.start"))}</h2>
        <p class="muted">{h(tr(lang, "evaluate.form_help"))}</p>
        <p class="notice">{h(tr(lang, "evaluate.key_warning"))}</p>
        <form method="post" action="/evaluate/start" id="evaluate-form">
          <div class="manager-grid">
            <div>
              {select_static('provider', tr(lang, 'field.provider'), provider_options, 'mock', required=True)}
              {api_key_field('target_api_key', tr(lang, 'field.target_api_key'), section='target')}
              {input_field('ollama_base_url', tr(lang, 'field.ollama_base_url'), DEFAULT_OLLAMA_BASE_URL)}
              {model_select_field('target_models', tr(lang, 'field.target_model'), 'mock-vlm', lang, prefix='target', multiple=True)}
            </div>
            <div>
              {toggle_group('modes', tr(lang, 'field.mode'), mode_options, selected=['single', 'two_stage', 'video_only'])}
              {select_static('judge_provider', tr(lang, 'field.judge_provider'), provider_options, 'mock', required=True)}
              {api_key_field('judge_api_key', tr(lang, 'field.judge_api_key'), section='judge')}
              {input_field('judge_ollama_base_url', tr(lang, 'field.judge_ollama_base_url'), DEFAULT_OLLAMA_BASE_URL)}
              {model_select_field('judge_model', tr(lang, 'field.judge_model'), 'mock-judge', lang, prefix='judge')}
            </div>
          </div>
          <button type="submit"{disabled} id="evaluate-submit">{h(tr(lang, "button.start_evaluation"))}</button>
        </form>
      </section>
      <section class="panel">
        <h2>{h(tr(lang, "evaluate.history"))}</h2>
        <div class="table-scroll"><table class="wide-table">
          <thead><tr><th>{h(tr(lang, "table.id"))}</th><th>{h(tr(lang, "table.status"))}</th><th>{h(tr(lang, "field.provider"))}</th><th>{h(tr(lang, "field.mode"))}</th><th>{h(tr(lang, "table.created_at"))}</th><th>{h(tr(lang, "table.actions"))}</th></tr></thead>
          <tbody>{rows or empty_row(6, tr(lang, "evaluate.empty"))}</tbody>
        </table></div>
      </section>
    </div>
    <script>
    const providerConfig = {browser_config};
    const modelHelp = {tr(lang, "evaluate.models_help")!r};
    function isHosted(provider) {{
      return Object.prototype.hasOwnProperty.call(providerConfig.hosted, provider);
    }}
    function current(section, name) {{
      return document.querySelector(section === 'target' ? `[name="${{name}}"]` : `[name="judge_${{name}}"]`);
    }}
    function setVisible(element, visible) {{
      if (element) element.closest('.field').style.display = visible ? '' : 'none';
    }}
    function selectedValues(select) {{
      return Array.from(select.selectedOptions).map(option => option.value).filter(Boolean);
    }}
    function setOptions(select, models, selected) {{
      const keep = new Set(selected && selected.length ? selected : []);
      select.innerHTML = '';
      for (const model of Array.from(new Set(models.filter(Boolean)))) {{
        const option = document.createElement('option');
        option.value = model;
        option.textContent = model;
        option.selected = keep.has(model) || (!keep.size && !select.multiple && select.options.length === 0);
        select.appendChild(option);
      }}
      if (select.multiple && !selectedValues(select).length && select.options.length) select.options[0].selected = true;
    }}
    function syncSection(section, forceDefault = false) {{
      const provider = current(section, 'provider').value;
      const apiKey = section === 'target' ? document.querySelector('[name="target_api_key"]') : document.querySelector('[name="judge_api_key"]');
      const ollama = section === 'target' ? document.querySelector('[name="ollama_base_url"]') : document.querySelector('[name="judge_ollama_base_url"]');
      const select = section === 'target' ? document.querySelector('[name="target_models"]') : document.querySelector('[name="judge_model"]');
      setVisible(apiKey, isHosted(provider));
      setVisible(ollama, provider === 'ollama');
      const fallback = providerConfig.defaults[provider] || '';
      if (fallback && (forceDefault || !select.options.length)) setOptions(select, [fallback], [fallback]);
    }}
    async function refreshModels(section) {{
      const provider = current(section, 'provider').value;
      const select = section === 'target' ? document.querySelector('[name="target_models"]') : document.querySelector('[name="judge_model"]');
      const status = document.getElementById(section + '-model-status');
      const apiKey = section === 'target' ? document.querySelector('[name="target_api_key"]').value : document.querySelector('[name="judge_api_key"]').value;
      const ollama = section === 'target' ? document.querySelector('[name="ollama_base_url"]').value : document.querySelector('[name="judge_ollama_base_url"]').value;
      const selected = selectedValues(select);
      const params = new URLSearchParams({{ provider, api_key: apiKey, ollama_base_url: ollama }});
      status.textContent = modelHelp;
      const response = await fetch('/evaluate/models?' + params.toString());
      const payload = await response.json();
      if (payload.ok && payload.models.length) {{
        setOptions(select, payload.models, selected);
        status.textContent = '';
      }} else {{
        const fallback = providerConfig.defaults[provider] || '';
        if (fallback && !select.options.length) setOptions(select, [fallback], [fallback]);
        status.textContent = payload.error || modelHelp;
      }}
    }}
    function restorePersistedInputs() {{
      for (const element of document.querySelectorAll('[data-persist-key]')) {{
        const value = localStorage.getItem(element.dataset.persistKey);
        if (value !== null) {{
          if (element instanceof HTMLSelectElement && element.multiple) setOptions(element, value.split('\\n'), value.split('\\n'));
          else element.value = value;
        }}
        const persist = () => {{
          const next = element instanceof HTMLSelectElement && element.multiple ? selectedValues(element).join('\\n') : element.value;
          localStorage.setItem(element.dataset.persistKey, next);
        }};
        element.addEventListener('input', persist);
        element.addEventListener('change', persist);
      }}
    }}
    restorePersistedInputs();
    for (const section of ['target', 'judge']) {{
      current(section, 'provider').addEventListener('change', () => syncSection(section, true));
      document.getElementById(section + '-refresh-models').addEventListener('click', () => refreshModels(section));
      syncSection(section);
    }}
    startEvaluationProgressPolling();
    </script>
    """
    return page(tr(lang, "evaluate.title"), body, message, lang)


def evaluate_run_detail(run: dict[str, Any], message: str = "", lang: str = "zh") -> bytes:
    config = run.get("config", {})
    summary = run.get("summary")
    mode_text = ", ".join(config.get("modes", [])) or config.get("mode", "")
    summary_html = f"<pre>{h(json.dumps(summary, ensure_ascii=False, indent=2))}</pre>" if summary else '<span class="muted">-</span>'
    error_html = f"<p class=\"notice\">{h(run.get('error', ''))}</p>" if run.get("error") else ""
    output_dir = str(run.get("output_dir", ""))
    body = f"""
    <h1>{h(tr(lang, "evaluate.detail"))} {h(run['run_id'])}</h1>
    {error_html}
    <div class="grid">
      <section class="panel">
        <h2>{h(tr(lang, "table.status"))}</h2>
        <table>
          <tbody>
            <tr><th>{h(tr(lang, "table.status"))}</th><td>{h(status_text(run.get('status', ''), lang))}{evaluation_progress_html(run)}</td></tr>
            <tr><th>{h(tr(lang, "field.provider"))}</th><td>{h(config.get('provider', ''))}</td></tr>
            <tr><th>{h(tr(lang, "field.target_model"))}</th><td>{h(', '.join(config.get('target_models', []) or [config.get('target_model', '')]))}</td></tr>
            <tr><th>{h(tr(lang, "field.mode"))}</th><td>{h(mode_text)}</td></tr>
            <tr><th>{h(tr(lang, "field.judge_provider"))}</th><td>{h(config.get('judge_provider', ''))}</td></tr>
            <tr><th>{h(tr(lang, "table.output_dir"))}</th><td><code>{h(output_dir)}</code></td></tr>
          </tbody>
        </table>
      </section>
      <section class="panel">
        <h2>{h(tr(lang, "evaluate.logs"))}</h2>
        <p><code>{h(output_dir)}/dataset.jsonl</code></p>
        <p><code>{h(output_dir)}/call_logs.jsonl</code></p>
        <p><code>{h(output_dir)}/results.jsonl</code></p>
        <p><code>{h(output_dir)}/summary.json</code></p>
        <p><code>{h(output_dir)}/detailed_report.json</code></p>
        <p><code>{h(output_dir)}/questionnaires/</code></p>
        <p><a class="button secondary" href="/evaluate/runs/{h(run['run_id'])}/data">{h(tr(lang, "button.view_data"))}</a></p>
      </section>
    </div>
    <section class="panel">
      <h2>{h(tr(lang, "table.summary"))}</h2>
      {summary_html}
    </section>
    <script>startEvaluationProgressPolling();</script>
    """
    return page(tr(lang, "evaluate.detail"), body, message, lang)


def evaluate_run_data(run: dict[str, Any], report: dict[str, Any], message: str = "", lang: str = "zh") -> bytes:
    if not report:
        body = f"""
        <h1>{h(tr(lang, "evaluate.data_detail"))}</h1>
        <section class="panel"><p class="notice">{h(tr(lang, "evaluate.report_missing"))}</p></section>
        """
        return page(tr(lang, "evaluate.data_detail"), body, message, lang)
    summary = report.get("summary", {})
    if isinstance(report.get("model_reports"), dict):
        model_html = "".join(
            f"<section class=\"panel stack\"><h2>{h(model)}</h2>{evaluate_run_data(run, model_report, message, lang).decode('utf-8').split('<main>', 1)[-1].split('</main>', 1)[0]}</section>"
            for model, model_report in report["model_reports"].items()
            if isinstance(model_report, dict)
        )
        body = f"<h1>{h(tr(lang, 'evaluate.data_detail'))} {h(run['run_id'])}</h1>{model_html}"
        return page(tr(lang, "evaluate.data_detail"), body, message, lang)
    samples = report.get("samples", [])
    sample_html = "".join(evaluation_sample_detail(sample, lang) for sample in samples)
    body = f"""
    <h1>{h(tr(lang, "evaluate.data_detail"))} {h(run['run_id'])}</h1>
    <section class="panel">
      <table>
        <tbody>
          <tr><th>{h(tr(lang, "table.duration"))}</th><td>{h(report.get('total_latency_ms'))} ms</td></tr>
          <tr><th>{h(tr(lang, "field.mode"))}</th><td>{h(', '.join(report.get('modes', [])))}</td></tr>
          <tr><th>{h(tr(lang, "table.summary"))}</th><td><pre>{h(json.dumps(summary.get('by_mode', {}), ensure_ascii=False, indent=2))}</pre></td></tr>
        </tbody>
      </table>
    </section>
    {sample_html or f'<section class="panel muted">{h(tr(lang, "expressions.empty"))}</section>'}
    """
    return page(tr(lang, "evaluate.data_detail"), body, message, lang)


def evaluation_sample_detail(sample: dict[str, Any], lang: str) -> str:
    results = sample.get("results", {})
    result_html = "".join(evaluation_result_detail(mode, result, lang) for mode, result in results.items())
    questionnaire = sample.get("questionnaire")
    questionnaire_html = (
        f"<pre>{h(json.dumps(questionnaire, ensure_ascii=False, indent=2))}</pre>"
        if questionnaire
        else f'<span class="muted">{h(tr(lang, "questionnaire.completed"))}: -</span>'
    )
    return f"""
    <section class="panel stack">
      <h2>{h(sample.get('sample_id', ''))}</h2>
      <table>
        <tbody>
          <tr><th>{h(tr(lang, "table.user"))}</th><td><pre>{h(json.dumps(sample.get('user'), ensure_ascii=False, indent=2))}</pre></td></tr>
          <tr><th>{h(tr(lang, "table.screenshot"))}</th><td><pre>{h(json.dumps(sample.get('screenshot'), ensure_ascii=False, indent=2))}</pre></td></tr>
          <tr><th>{h(tr(lang, "table.video"))}</th><td><code>{h(sample.get('video_path', ''))}</code></td></tr>
          <tr><th>{h(tr(lang, "field.self_gesture"))}</th><td>{h(sample.get('ground_truth_gesture_description', ''))}</td></tr>
          <tr><th>{h(tr(lang, "field.self_intent"))}</th><td>{h(sample.get('ground_truth_intent', ''))}</td></tr>
          <tr><th>{h(tr(lang, "evaluate.questionnaires"))}</th><td>{questionnaire_html}</td></tr>
        </tbody>
      </table>
      {result_html}
    </section>
    """


def evaluation_result_detail(mode: str, result: dict[str, Any], lang: str) -> str:
    calls = result.get("target_calls", [])
    judge_call = result.get("judge_call")
    calls_html = "".join(evaluation_call_detail(call, lang) for call in calls)
    if judge_call:
        calls_html += evaluation_call_detail(judge_call, lang)
    return f"""
    <div class="stack">
      <h3>{h(mode)}</h3>
      <table>
        <tbody>
          <tr><th>{h(tr(lang, "table.summary"))}</th><td><pre>{h(json.dumps(result.get('prediction'), ensure_ascii=False, indent=2))}</pre></td></tr>
          <tr><th>Judge</th><td><pre>{h(json.dumps(result.get('judge'), ensure_ascii=False, indent=2))}</pre></td></tr>
        </tbody>
      </table>
      {calls_html}
    </div>
    """


def evaluation_call_detail(call: dict[str, Any], lang: str) -> str:
    return f"""
    <details>
      <summary>{h(call.get('role', ''))} · {h(call.get('provider', ''))}/{h(call.get('model', ''))} · {h(call.get('latency_ms', ''))} ms</summary>
      <pre>{h(json.dumps(call, ensure_ascii=False, indent=2))}</pre>
    </details>
    """


def screenshot_source_value(screenshot: dict[str, Any]) -> str:
    raw = str(screenshot.get("screen_source") or "").strip()
    if raw == "ai_generated":
        return "ai_generated"
    return "real_upload"


def screenshot_ai_model_value(screenshot: dict[str, Any]) -> str:
    raw = str(screenshot.get("screen_generator_version") or "").strip()
    return raw if raw in {"gemini", "gpt_image"} else ""


def screenshot_source_choices(lang: str) -> list[tuple[str, str]]:
    return [
        ("real_upload", tr(lang, "screenshots.source.real_upload")),
        ("ai_generated", tr(lang, "screenshots.source.ai_generated")),
    ]


def system_os_choices(lang: str) -> list[tuple[str, str]]:
  return [
    ("windows", "Windows"),
    ("mac", "Mac"),
  ]


def screenshot_ai_model_choices(lang: str) -> list[tuple[str, str]]:
    return [
        ("", tr(lang, "option.select")),
        ("gemini", tr(lang, "screenshots.ai_model.gemini")),
        ("gpt_image", tr(lang, "screenshots.ai_model.gpt_image")),
    ]


def screenshot_source_label(screenshot: dict[str, Any], lang: str) -> str:
    return tr(lang, f"screenshots.source.{screenshot_source_value(screenshot)}")


def screenshot_ai_model_label(screenshot: dict[str, Any], lang: str) -> str:
    value = screenshot_ai_model_value(screenshot)
    return tr(lang, f"screenshots.ai_model.{value}") if value else "-"


def screenshot_form(action: str, screenshot: dict[str, Any] | None = None, lang: str = "zh") -> str:
    screenshot = screenshot or {}
    source = screenshot_source_value(screenshot)
    ai_model = screenshot_ai_model_value(screenshot)
    system_os = screenshot.get("system_os", "windows") or "windows"
    collection_checked = " checked" if int(screenshot.get("collection_enabled", 0)) else ""
    return f"""
    <form method="post" action="{h(action)}" enctype="multipart/form-data" class="screenshot-form">
      <div class="field">
        <label for="screenshot-files">{h(tr(lang, 'field.screenshot_file'))}</label>
        <input id="screenshot-files" name="screenshot_files" type="file" accept="image/png,image/jpeg,image/webp,image/bmp,image/gif" multiple>
      </div>
      {select_static('system_os', tr(lang, 'field.system_os'), system_os_choices(lang), system_os, required=True)}
      <div class="field">
        <label class="inline-choice"><input name="collection_enabled" type="checkbox" value="1"{collection_checked}> {h(tr(lang, "nav.collect"))}</label>
      </div>
      {select_static('screen_source', tr(lang, 'field.screen_source'), screenshot_source_choices(lang), source, required=True)}
      <div data-ai-model-field>
        {select_static('screen_generator_version', tr(lang, 'field.screen_generator_version'), screenshot_ai_model_choices(lang), ai_model)}
      </div>
      {textarea_field('notes', tr(lang, 'field.notes'), screenshot.get('notes', ''))}
      <button type="submit">{h(tr(lang, "button.save_screenshot"))}</button>
    </form>
    <script>
    for (const form of document.querySelectorAll('.screenshot-form')) {{
      const source = form.querySelector('[name="screen_source"]');
      const modelWrap = form.querySelector('[data-ai-model-field]');
      const model = form.querySelector('[name="screen_generator_version"]');
      function syncAiModel() {{
        const isAi = source.value === 'ai_generated';
        modelWrap.style.display = isAi ? '' : 'none';
        model.required = isAi;
        if (!isAi) model.value = '';
      }}
      source.addEventListener('change', syncAiModel);
      syncAiModel();
    }}
    </script>
    """


def record_edit_form(
    action: str,
    *,
    users: list[dict[str, Any]],
    screenshots: list[dict[str, Any]],
    record: dict[str, Any],
    lang: str = "zh",
) -> str:
    return f"""
    <form method="post" action="{h(action)}">
      {select_field('user_id', tr(lang, 'field.user_source'), users, 'user_id', 'display_name', record.get('user_id', ''), lang, required=True)}
      {screenshot_select_field('screenshot_id', tr(lang, 'field.screenshot'), screenshots, record.get('screenshot_id', ''), lang, required=True)}
      <div class="field">
        <label>{h(tr(lang, 'table.video'))}</label>
        {video_preview(record, lang)}
      </div>
      {textarea_field('self_gesture_description', tr(lang, 'field.self_gesture'), record.get('self_gesture_description', ''), required=True)}
      {textarea_field('self_intent_description', tr(lang, 'field.self_intent'), record.get('self_intent_description', ''), required=True)}
      {textarea_field('notes', tr(lang, 'field.notes'), record.get('notes', ''))}
      <button type="submit">{h(tr(lang, "button.save_expression"))}</button>
    </form>
    """


def record_form(
    action: str,
    *,
    users: list[dict[str, Any]],
    screenshots: list[dict[str, Any]],
    record: dict[str, Any] | None = None,
    selected_user_id: str | None = None,
    selected_screenshot_id: str | None = None,
    lang: str = "zh",
) -> str:
    record = record or {}
    user_value = record.get("user_id") or selected_user_id or ""
    screenshot_value = record.get("screenshot_id") or selected_screenshot_id or ""
    return f"""
    <form method="post" action="{h(action)}">
      {select_field('user_id', tr(lang, 'field.user_source'), users, 'user_id', 'display_name', user_value, lang, required=True)}
      {screenshot_select_field('screenshot_id', tr(lang, 'field.screenshot'), screenshots, screenshot_value, lang, required=True)}
      {input_field('video_path', tr(lang, 'field.video_path'), record.get('video_path', ''), required=True)}
      {textarea_field('self_gesture_description', tr(lang, 'field.self_gesture'), record.get('self_gesture_description', ''), required=True)}
      {textarea_field('self_intent_description', tr(lang, 'field.self_intent'), record.get('self_intent_description', ''), required=True)}
      {textarea_field('notes', tr(lang, 'field.notes'), record.get('notes', ''))}
      <button type="submit">{h(tr(lang, "button.save_expression"))}</button>
    </form>
    """


def user_filter_select(users: list[dict[str, Any]], selected: str, lang: str) -> str:
    options = [("", tr(lang, "filter.all"))]
    options.extend((str(user["user_id"]), str(user.get("display_name") or user["user_id"])) for user in users)
    return select_static("user_id", tr(lang, "table.user"), options, selected)


def screenshot_filter_select(screenshots: list[dict[str, Any]], selected: str, lang: str) -> str:
    options = [("", tr(lang, "filter.all"))]
    options.extend((str(screenshot["screenshot_id"]), str(screenshot["screenshot_id"])) for screenshot in screenshots)
    return select_static("screenshot_id", tr(lang, "table.screenshot"), options, selected)


def boolean_filter_select(name: str, label: str, selected: str, lang: str) -> str:
    return select_static(
        name,
        label,
        [("", tr(lang, "filter.all")), ("yes", tr(lang, "filter.yes")), ("no", tr(lang, "filter.no"))],
        selected,
    )


def record_status_badges(record: dict[str, Any], lang: str) -> str:
    judged = bool(record.get("evaluation_judged"))
    success = bool(record.get("evaluation_success"))
    judged_badge = f'<span class="badge {"ok" if judged else ""}">{h(tr(lang, "table.judged"))}: {h(tr(lang, "filter.yes" if judged else "filter.no"))}</span>'
    success_badge = f'<span class="badge {"ok" if success else "warn"}">{h(tr(lang, "table.success"))}: {h(tr(lang, "filter.yes" if success else "filter.no"))}</span>'
    return f'<div class="actions">{judged_badge}{success_badge}</div>'


def record_row(record: dict[str, Any], lang: str, include_user: bool = False, include_screenshot: bool = False) -> str:
    cells = ""
    if include_user:
        cells += f"<td><a href=\"/users/{record['user_id']}\">{h(record.get('display_name', record['user_id']))}</a><br><code>{h(record['user_id'])}</code></td>"
    if include_screenshot:
        cells += f"<td><a href=\"/screenshots/{record['screenshot_id']}\">{h(record['screenshot_id'])}</a><br>{screenshot_preview(record, lang, 'record-thumb')}</td>"
    cells += f"""
      <td>{video_preview(record, lang)}</td>
      <td>{h(record['self_gesture_description'])}</td>
      <td>{h(record['self_intent_description'])}</td>
    """
    if include_user and include_screenshot:
        cells += f"<td>{record_status_badges(record, lang)}</td>"
    if not include_user and not include_screenshot:
        cells += f"<td>{h(record.get('notes', ''))}</td>"
    cells += f"<td>{actions_edit_delete('/records', record['record_id'], lang)}</td>"
    return f"<tr>{cells}</tr>"


def video_preview(record: dict[str, Any], lang: str) -> str:
    raw_path = str(record.get("video_path", ""))
    path = Path(raw_path)
    if path.is_file():
        return f'<video controls preload="metadata" style="max-width:220px;width:100%;display:block;" src="/media?path={quote(str(path))}"></video>'
    return f'<span class="muted">{h(tr(lang, "video.missing"))}</span>'


def evaluation_run_row(run: dict[str, Any], lang: str) -> str:
    config = run.get("config", {})
    mode_text = ", ".join(config.get("modes", [])) or config.get("mode", "")
    return f"""
    <tr>
      <td><code>{h(run['run_id'])}</code></td>
      <td>{h(status_text(run.get('status', ''), lang))}{evaluation_progress_html(run)}</td>
      <td>{h(config.get('provider', ''))}</td>
      <td>{h(mode_text)}</td>
      <td>{h(run.get('created_at', ''))}</td>
      <td>
        <div class="actions">
          <a class="button secondary" href="/evaluate/runs/{h(run['run_id'])}">{h(tr(lang, "button.open"))}</a>
          <a class="button secondary" href="/evaluate/runs/{h(run['run_id'])}/data">{h(tr(lang, "button.view_data"))}</a>
        </div>
      </td>
    </tr>
    """


def status_text(status: str, lang: str) -> str:
    key = f"status.{status}"
    translated = tr(lang, key)
    return translated if translated != key else status


def evaluation_progress_html(run: dict[str, Any]) -> str:
    summary = run.get("summary") or {}
    progress = summary.get("progress") if isinstance(summary, dict) else None
    if not isinstance(progress, dict) or not progress.get("models"):
        return f'<div class="progress-stack" data-eval-progress data-run-id="{h(run.get("run_id", ""))}"></div>'
    rows = []
    for item in progress.get("models", {}).values():
        total = int(item.get("total") or 0)
        completed = int(item.get("completed") or 0)
        percent = int(item.get("percent") or (round((completed / total) * 100) if total else 0))
        label = f"{item.get('provider', '')}/{item.get('model', '')}"
        status = item.get("status", "")
        error = f'<span class="muted">{h(item.get("error", ""))}</span>' if item.get("error") else ""
        rows.append(
            f'<div class="progress-row"><div class="progress-label"><span>{h(label)}</span><span>{h(status)} {percent}%</span></div>'
            f'<progress max="{max(total, 1)}" value="{completed}"></progress>{error}</div>'
        )
    return f'<div class="progress-stack" data-eval-progress data-run-id="{h(run.get("run_id", ""))}">{"".join(rows)}</div>'


def screenshot_preview(screenshot: dict[str, Any], lang: str = "zh", extra_class: str = "") -> str:
    path = Path(str(screenshot.get("screenshot_path", "")))
    classes = "thumb" if not extra_class else f"thumb {extra_class}"
    if path.is_file():
        return f'<img class="{h(classes)}" alt="{h(tr(lang, "screenshot.preview"))}" src="/media?path={quote(str(path))}">'
    return f'<span class="muted">{h(tr(lang, "screenshot.no_preview"))}</span>'


def input_field(name: str, label: str, value: Any = "", required: bool = False) -> str:
    req = " required" if required else ""
    return f'<div class="field"><label for="{h(name)}">{h(label)}</label><input id="{h(name)}" name="{h(name)}" value="{h(str(value or ""))}"{req}></div>'


def api_key_field(name: str, label: str, section: str) -> str:
    return f'<div class="field" data-section="{h(section)}"><label for="{h(name)}">{h(label)}</label><input id="{h(name)}" name="{h(name)}" type="text" autocomplete="off" data-persist-key="gesture_eval.{h(name)}"></div>'


def target_models_field(name: str, label: str, value: str, lang: str) -> str:
    return f"""
    <div class="field">
      <label for="{h(name)}">{h(label)}</label>
      <div class="actions">
        <button type="button" class="secondary" id="target-refresh-models">{h(tr(lang, "button.refresh_models"))}</button>
      </div>
      <textarea id="{h(name)}" name="{h(name)}" required data-persist-key="gesture_eval.{h(name)}">{h(value)}</textarea>
      <div id="target-model-choices" class="actions"></div>
      <p id="target-model-status" class="muted">{h(tr(lang, "evaluate.models_help"))}</p>
    </div>
    """


def model_input(name: str, label: str, value: str, lang: str, prefix: str) -> str:
    return f"""
    <div class="field">
      <label for="{h(name)}">{h(label)}</label>
      <div class="actions">
        <button type="button" class="secondary" id="{h(prefix)}-refresh-models">{h(tr(lang, "button.refresh_models"))}</button>
      </div>
      <input id="{h(name)}" name="{h(name)}" value="{h(value)}" required list="{h(prefix)}-model-options" data-persist-key="gesture_eval.{h(name)}">
      <datalist id="{h(prefix)}-model-options"></datalist>
      <p id="{h(prefix)}-model-status" class="muted">{h(tr(lang, "evaluate.models_help"))}</p>
    </div>
    """


def checkbox_group(name: str, label: str, choices: list[tuple[str, str]], selected: list[str]) -> str:
    inputs = []
    for value, text in choices:
        checked = " checked" if value in selected else ""
        element_id = f"{name}-{value}"
        inputs.append(
            f'<label class="inline-choice" for="{h(element_id)}">'
            f'<input id="{h(element_id)}" name="{h(name)}" type="checkbox" value="{h(value)}"{checked}> {h(text)}</label>'
        )
    return f'<div class="field"><span>{h(label)}</span><div class="actions">{"".join(inputs)}</div></div>'


def file_field(name: str, label: str, accept: str = "") -> str:
    accept_attr = f' accept="{h(accept)}"' if accept else ""
    return f'<div class="field"><label for="{h(name)}">{h(label)}</label><input id="{h(name)}" name="{h(name)}" type="file"{accept_attr}></div>'


def textarea_field(name: str, label: str, value: Any = "", required: bool = False) -> str:
    req = " required" if required else ""
    return f'<div class="field"><label for="{h(name)}">{h(label)}</label><textarea id="{h(name)}" name="{h(name)}"{req}>{h(str(value or ""))}</textarea></div>'


def select_field(
    name: str,
    label: str,
    rows: list[dict[str, Any]],
    value_key: str,
    text_key: str,
    selected: str,
    lang: str,
    required: bool = False,
) -> str:
    req = " required" if required else ""
    options = [f'<option value="">{h(tr(lang, "option.select"))}</option>']
    for row in rows:
        value = str(row[value_key])
        label_text = f"{row.get(text_key, value)} ({value})"
        attr = " selected" if value == selected else ""
        options.append(f'<option value="{h(value)}"{attr}>{h(label_text)}</option>')
    return f'<div class="field"><label for="{h(name)}">{h(label)}</label><select id="{h(name)}" name="{h(name)}"{req}>{"".join(options)}</select></div>'


def screenshot_select_field(name: str, label: str, screenshots: list[dict[str, Any]], selected: str, lang: str, required: bool = False) -> str:
    req = " required" if required else ""
    options = [f'<option value="">{h(tr(lang, "option.select"))}</option>']
    for screenshot in screenshots:
        value = str(screenshot["screenshot_id"])
        attr = " selected" if value == selected else ""
        options.append(f'<option value="{h(value)}"{attr}>{h(value)}</option>')
    return f'<div class="field"><label for="{h(name)}">{h(label)}</label><select id="{h(name)}" name="{h(name)}"{req}>{"".join(options)}</select></div>'


def actions_edit_delete(base: str, item_id: str, lang: str) -> str:
    return f"""
    <div class="actions">
      <a class="button secondary" href="{base}/{h(item_id)}">{h(tr(lang, "button.open"))}</a>
      <form class="inline-form" method="post" action="{base}/{h(item_id)}/delete">
        <button class="danger" type="submit">{h(tr(lang, "button.delete"))}</button>
      </form>
    </div>
    """


def message_text(message: str, lang: str) -> str:
    if message.startswith("exported:"):
        count = message.split(":", 1)[1]
        return tr(lang, "msg.exported", count=count)
    if message.startswith("imported:"):
        _prefix, count, skipped = (message.split(":") + ["0", "0"])[:3]
        return tr(lang, "msg.imported", count=count, skipped=skipped)
    key = f"msg.{message}"
    translated = tr(lang, key)
    return translated if translated != key else message


def empty_row(colspan: int, text: str) -> str:
    return f'<tr><td colspan="{colspan}" class="muted">{h(text)}</td></tr>'


def active(current: str, expected: str) -> str:
    return "active" if current == expected else ""


def collect_start_page(
    screenshot_count: int,
    users: list[dict[str, Any]],
    message: str = "",
    lang: str = "zh",
    service_mode: str = "collect",
) -> bytes:
    disabled = " disabled" if screenshot_count <= 0 else ""
    warning = f'<p class="notice">{h(tr(lang, "collect.no_screenshots"))}</p>' if screenshot_count <= 0 else ""
    user_options = "".join(f"<option value=\"{h(user['display_name'])}\"></option>" for user in users) if service_mode == "admin" else ""
    list_attr = ' list="collect-usernames"' if user_options else ""
    datalist = f"<datalist id=\"collect-usernames\">{user_options}</datalist>" if user_options else ""
    body = f"""
    <h1>{h(tr(lang, "collect.title"))}</h1>
    {warning}
    <section class="panel">
      <form method="post" action="/collect/start">
        <div class="field">
          <label for="collect-username">{h(tr(lang, 'collect.username'))}</label>
          <input id="collect-username" name="username"{list_attr} autocomplete="off" required>
          {datalist}
        </div>
        {select_static('sampling_mode', tr(lang, 'collect.sampling_mode'), [('random', tr(lang, 'collect.random')), ('sequential', tr(lang, 'collect.sequential'))], 'random')}
        {select_static('target_count', tr(lang, 'collect.target_count'), collect_count_choices(lang), 'all', required=True)}
        <button type="submit"{disabled}>{h(tr(lang, "collect.start"))}</button>
      </form>
    </section>
    """
    return page(tr(lang, "collect.title"), body, message, lang, service_mode=service_mode)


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
    return page(tr(lang, "collect.confirm_title"), body, message, lang, service_mode="collect")


def collect_session_page(
    session: dict[str, Any],
    item: dict[str, Any],
    message: str = "",
    lang: str = "zh",
    mediapipe_assets: str = "cdn",
    screenshot_url: str | None = None,
) -> bytes:
    completed = int(item.get("completed_count", 0))
    total = int(item.get("total_count", 0))
    current = completed + 1
    mp_config = mediapipe_config(mediapipe_assets)
    image_url = screenshot_url or f"/media?path={quote(str(item['screenshot_path']))}"
    body = f"""
    <h1>{h(tr(lang, "collect.title"))}</h1>
    <section class="panel">
      <p class="muted">{h(tr(lang, "collect.progress"))}: {current} / {total}</p>
      <p>{h(tr(lang, "collect.record_hint"))}</p>
      <p class="notice">{h(tr(lang, "collect.original_video_notice"))}</p>
      <div class="collect-layout">
        <div class="collect-screenshot-stage">
          <img id="screenshot-image" src="{h(image_url)}" alt="{h(tr(lang, 'screenshot.preview'))}">
          <canvas id="screenshot-canvas" class="landmark-canvas" style="position:absolute;left:0;top:0;width:100%;height:100%;pointer-events:none;"></canvas>
        </div>
        <div class="collect-camera-panel">
          <div class="collect-camera-stage">
            <video id="preview" playsinline></video>
            <canvas id="video-canvas" class="landmark-canvas" style="position:absolute;left:0;top:0;width:100%;height:100%;pointer-events:none;"></canvas>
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
    let stream = null;
    let recorder = null;
    let chunks = [];
    let recordedBlob = null;
    let handDetectedDuringRecording = false;
    let isRecording = false;
    let handLandmarker = null;
    let lastVideoTime = -1;

    const HAND_CONNECTIONS = [
      [0,1],[1,2],[2,3],[3,4],
      [0,5],[5,6],[6,7],[7,8],
      [5,9],[9,10],[10,11],[11,12],
      [9,13],[13,14],[14,15],[15,16],
      [13,17],[17,18],[18,19],[19,20],
      [0,17]
    ];

    async function initMediaPipe() {{
      try {{
        const vision = await FilesetResolver.forVisionTasks(mpConfig.wasmRoot);
        handLandmarker = await HandLandmarker.createFromOptions(vision, {{
          baseOptions: {{ modelAssetPath: mpConfig.modelPath }},
          runningMode: 'VIDEO',
          numHands: 2,
          minHandDetectionConfidence: 0.5,
          minHandPresenceConfidence: 0.5,
          minTrackingConfidence: 0.5
        }});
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
      if (canvas.width !== width || canvas.height !== height) {{
        canvas.width = width;
        canvas.height = height;
      }}
    }}

    function drawLandmarks(ctx, canvas, anchor, landmarks) {{
      resizeCanvas(canvas, anchor);
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.lineWidth = 3;
      ctx.strokeStyle = '#00d084';
      ctx.fillStyle = '#ff375f';
      for (const hand of landmarks) {{
        for (const [start, end] of HAND_CONNECTIONS) {{
          const a = hand[start];
          const b = hand[end];
          ctx.beginPath();
          ctx.moveTo(a.x * canvas.width, a.y * canvas.height);
          ctx.lineTo(b.x * canvas.width, b.y * canvas.height);
          ctx.stroke();
        }}
        for (const point of hand) {{
          ctx.beginPath();
          ctx.arc(point.x * canvas.width, point.y * canvas.height, 4, 0, Math.PI * 2);
          ctx.fill();
        }}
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
            if (isRecording) {{
              handDetectedDuringRecording = true;
              handDetectedField.value = 'true';
            }}
          }} else {{
            resizeCanvas(videoCanvas, preview);
            videoCtx.clearRect(0, 0, videoCanvas.width, videoCanvas.height);
            resizeCanvas(screenshotCanvas, screenshotImage);
            screenshotCtx.clearRect(0, 0, screenshotCanvas.width, screenshotCanvas.height);
          }}
        }}
      }}
      requestAnimationFrame(landmarkLoop);
    }}

    async function ensureStream() {{
      if (!stream) {{
        stream = await navigator.mediaDevices.getUserMedia({{ video: true, audio: false }});
      }}
      preview.srcObject = stream;
      preview.muted = true;
      await preview.play();
    }}

    async function startRecording() {{
      await ensureStream();
      chunks = [];
      recordedBlob = null;
      handDetectedDuringRecording = false;
      handDetectedField.value = 'false';
      isRecording = true;
      recorder = new MediaRecorder(stream, {{ mimeType: 'video/webm' }});
      recorder.ondataavailable = event => {{ if (event.data.size > 0) chunks.push(event.data); }};
      recorder.onstop = () => {{
        recordedBlob = new Blob(chunks, {{ type: 'video/webm' }});
        isRecording = false;
        resizeCanvas(videoCanvas, preview);
        videoCtx.clearRect(0, 0, videoCanvas.width, videoCanvas.height);
        statusText.textContent = {tr(lang, "collect.video_ready")!r};
        againButton.disabled = false;
      }};
      recorder.start();
      againButton.disabled = true;
      statusText.textContent = '';
      setTimeout(() => {{ if (recorder && recorder.state === 'recording') recorder.stop(); }}, 3000);
    }}

    async function startCountdownAndRecord() {{
      let remaining = 3;
      statusText.textContent = {tr(lang, "collect.countdown")!r}.replace('{{seconds}}', remaining);
      const timer = setInterval(() => {{
        remaining -= 1;
        if (remaining <= 0) {{
          clearInterval(timer);
          statusText.textContent = {tr(lang, "collect.recording")!r};
          startRecording();
        }} else {{
          statusText.textContent = {tr(lang, "collect.countdown")!r}.replace('{{seconds}}', remaining);
        }}
      }}, 1000);
    }}

    againButton.addEventListener('click', () => {{
      recordedBlob = null;
      handDetectedDuringRecording = false;
      handDetectedField.value = 'false';
      statusText.textContent = '';
      againButton.disabled = true;
      startCountdownAndRecord();
    }});

    form.addEventListener('submit', async event => {{
      event.preventDefault();
      if (!recordedBlob) {{
        alert({tr(lang, "collect.video_required")!r});
        return;
      }}
      if (!handDetectedDuringRecording) {{
        alert({tr(lang, "collect.hand_required")!r});
        return;
      }}
      const data = new FormData(form);
      data.set('hand_detected', handDetectedField.value);
      data.append('video_file', recordedBlob, 'gesture.webm');
      const response = await fetch(form.action, {{ method: 'POST', body: data }});
      if (response.redirected) {{
        window.location.href = response.url;
      }} else {{
        window.location.href = response.url || window.location.href;
      }}
    }});
    initMediaPipe().then(() => {{
      requestAnimationFrame(landmarkLoop);
      startCountdownAndRecord();
    }});
    </script>
    """
    return page(tr(lang, "collect.title"), body, message, lang, service_mode="collect")


def collect_finished_page(session: dict[str, Any], needs_questionnaire: bool, message: str = "", lang: str = "zh") -> bytes:
    next_link = (
        f"/collect/questionnaire/{session['user_id']}"
        if needs_questionnaire
        else "/collect"
    )
    next_text = tr(lang, "questionnaire.title") if needs_questionnaire else tr(lang, "collect.back_home")
    body = f"""
    <h1>{h(tr(lang, "collect.finished"))}</h1>
    <section class="panel">
      <p>{h(tr(lang, "collect.finished_body"))}</p>
      <a class="button" href="{h(next_link)}">{h(next_text)}</a>
    </section>
    """
    return page(tr(lang, "collect.finished"), body, message, lang, service_mode="collect")


def questionnaire_page(user: dict[str, Any], message: str = "", lang: str = "zh") -> bytes:
    body = f"""
    <h1>{h(tr(lang, "questionnaire.title"))}</h1>
    <section class="panel">
      <p>{h(tr(lang, "questionnaire.intro"))}</p>
      <form method="post" action="/collect/questionnaire/{h(user['user_id'])}">
        {select_static('computer_use_frequency', tr(lang, 'questionnaire.computer_use_frequency'), frequency_choices(lang), 'daily', required=True)}
        {select_static('vr_experience', tr(lang, 'questionnaire.vr_experience'), experience_choices(lang), 'none', required=True)}
        {select_static('gesture_device_experience', tr(lang, 'questionnaire.gesture_device_experience'), experience_choices(lang), 'beginner', required=True)}
        {select_static('dominant_hand', tr(lang, 'questionnaire.dominant_hand'), hand_choices(lang), 'right', required=True)}
        {textarea_field('notes', tr(lang, 'field.notes'))}
        <button type="submit">{h(tr(lang, "questionnaire.submit"))}</button>
      </form>
    </section>
    """
    return page(tr(lang, "questionnaire.title"), body, message, lang, service_mode="collect")


def select_static(name: str, label: str, choices: list[tuple[str, str]], selected: str, required: bool = False) -> str:
    req = " required" if required else ""
    options = []
    for value, text in choices:
        attr = " selected" if value == selected else ""
        options.append(f'<option value="{h(value)}"{attr}>{h(text)}</option>')
    return f'<div class="field"><label for="{h(name)}">{h(label)}</label><select id="{h(name)}" name="{h(name)}"{req}>{"".join(options)}</select></div>'


def collect_count_choices(lang: str) -> list[tuple[str, str]]:
    return [
        ("all", tr(lang, "collect.all")),
        ("1", "1"),
        ("3", "3"),
        ("5", "5"),
        ("10", "10"),
        ("20", "20"),
    ]


def frequency_choices(lang: str) -> list[tuple[str, str]]:
    return [
        ("daily", tr(lang, "choice.daily")),
        ("weekly", tr(lang, "choice.weekly")),
        ("monthly", tr(lang, "choice.monthly")),
        ("rarely", tr(lang, "choice.rarely")),
    ]


def experience_choices(lang: str) -> list[tuple[str, str]]:
    return [
        ("none", tr(lang, "choice.none")),
        ("beginner", tr(lang, "choice.beginner")),
        ("intermediate", tr(lang, "choice.intermediate")),
        ("experienced", tr(lang, "choice.experienced")),
    ]


def hand_choices(lang: str) -> list[tuple[str, str]]:
    return [
        ("right", tr(lang, "choice.right")),
        ("left", tr(lang, "choice.left")),
        ("both", tr(lang, "choice.both")),
    ]


def mediapipe_config(asset_mode: str) -> dict[str, str]:
    if asset_mode == "local":
        return {
            "module_url": "/assets/mediapipe/tasks-vision.esm.js",
            "wasmRoot": "/assets/mediapipe/wasm",
            "modelPath": "/assets/mediapipe/hand_landmarker.task",
        }
    return {
        "module_url": "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@latest",
        "wasmRoot": "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@latest/wasm",
        "modelPath": "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task",
    }


def h(value: Any) -> str:
    return escape(str(value), quote=True)
