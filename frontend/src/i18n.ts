import { computed, ref } from "vue";

export type Language = "zh" | "en";

const STORAGE_KEY = "gesture_atlas.language";

export const language = ref<Language>(initialLanguage());

const exact: Record<string, { zh: string; en: string }> = {
  dashboard: { zh: "Dashboard", en: "Dashboard" },
  questionnaireAdmin: { zh: "问卷管理", en: "Questionnaires" },
  screenshotsAdmin: { zh: "截图管理", en: "Screenshots" },
  recordsAdmin: { zh: "采集记录", en: "Collection Records" },
  usersAdmin: { zh: "用户管理", en: "Users" },
  evaluate: { zh: "评测", en: "Evaluation" },
  researchConsole: { zh: "Research Console", en: "Research Console" },
  adminSurface: { zh: "Admin Surface", en: "Admin Surface" },
  adminSubtitle: { zh: "围绕截图、手势、用户和评测结果组织本地数据。", en: "Organize local screenshots, gestures, users, and evaluation results." },
  adminHeroSubtitle: { zh: "按截图查看采集记录，按用户回看手势和问卷，按截图选择数据发起评测。", en: "Browse records by screenshot, review users and questionnaires, and launch evaluations from selected screenshots." },
  collectionMode: { zh: "Collection Mode", en: "Collection Mode" },
  fieldStudio: { zh: "Gesture Atlas Field Studio", en: "Gesture Atlas Field Studio" },
  collectHeroSubtitle: { zh: "采集流程、动态问卷和提交复核都在同一个轻量界面内完成。", en: "Collection, dynamic questionnaires, and submission review all happen in one lightweight flow." },
  participantFlow: { zh: "Participant Flow", en: "Participant Flow" },
  language: { zh: "语言", en: "Language" },
  providerSettings: { zh: "Provider API 设置", en: "Provider API Settings" },
  sharedApiKey: { zh: "共享 API Key", en: "Shared API Key" },
  openaiApiKey: { zh: "OpenAI API Key", en: "OpenAI API Key" },
  geminiApiKey: { zh: "Gemini API Key", en: "Gemini API Key" },
  googleGeminiApiKey: { zh: "Gemini Pro 第三方 API Key", en: "Gemini Pro third-party API Key" },
  googleGeminiBaseUrl: { zh: "Gemini Pro 第三方 Base URL", en: "Gemini Pro third-party Base URL" },
  openrouterApiKey: { zh: "OpenRouter API Key", en: "OpenRouter API Key" },
  openrouterBaseUrl: { zh: "OpenRouter Base URL", en: "OpenRouter Base URL" },
  qwenApiKey: { zh: "Qwen API Key", en: "Qwen API Key" },
  deepseekApiKey: { zh: "DeepSeek API Key", en: "DeepSeek API Key" },
  saveLocation: { zh: "保存位置：", en: "Saved to: " },
  configuredKeep: { zh: "已配置，留空则不变", en: "Configured; leave blank to keep unchanged" },
  cancel: { zh: "取消", en: "Cancel" },
  save: { zh: "保存", en: "Save" },
  providerSaved: { zh: "Provider API 已保存", en: "Provider APIs saved" },
  provider: { zh: "Provider", en: "Provider" },
  model: { zh: "Model", en: "Model" },
  userSources: { zh: "用户来源", en: "Users" },
  screenshotAssets: { zh: "截图素材", en: "Screenshots" },
  questionnaireResponses: { zh: "问卷回答", en: "Questionnaire Responses" },
  startCollection: { zh: "开始采集", en: "Start Collection" },
  username: { zh: "用户名", en: "Username" },
  participantEntry: { zh: "参与者入口", en: "Participant Entry" },
  gestureDataCollection: { zh: "手势数据采集", en: "Gesture Data Collection" },
  collectEntrySubtitle: { zh: "你将根据界面截图录制短手势视频，用自然语言表达你会怎样操作这个界面。", en: "You will record short hand-gesture videos while viewing interface screenshots, using natural gestures to show how you would operate the interface." },
  projectBriefTitle: { zh: "项目在研究什么", en: "What this study collects" },
  projectBriefBody: { zh: "我们希望收集人们面对真实电脑界面时自然做出的指向、选择、拖动、确认、打开、关闭等手势，以及这些手势背后的操作意图。", en: "We are collecting natural gestures people make when facing real computer interfaces, such as pointing, selecting, dragging, confirming, opening, or closing, together with the intended operation behind each gesture." },
  gestureBriefTitle: { zh: "你应该怎样做手势", en: "How to perform the gesture" },
  gestureBriefBody: { zh: "请先看清截图，想象你要完成一个具体操作，然后用一只或双手自然表达。不要表演固定动作标签，也不要只为了镜头摆姿势；像平时操作电脑一样表达即可。", en: "Look at the screenshot first, imagine one concrete action you want to perform, then express it naturally with one or both hands. Do not act out fixed gesture labels or pose for the camera; gesture as you would when operating a computer." },
  questionnaireBriefTitle: { zh: "问卷也很重要", en: "The questionnaire matters" },
  questionnaireBriefBody: { zh: "采集结束后的问卷用于理解你的设备经验和使用背景。必填题需要完整回答，空白问卷不会被提交。", en: "The final questionnaire helps us understand your device experience and background. Required questions must be completed; blank required answers will not be submitted." },
  participantReadiness: { zh: "开始前提示", en: "Before you start" },
  aboutThreeSecondsEach: { zh: "每条录制 4 秒", en: "4 seconds recorded each" },
  aboutThreeSecondsEachCopy: { zh: "每张截图会录制约 4 秒手部视频，完成后再填写手势和意图描述。", en: "Each screenshot records about 4 seconds of hand video, then asks for gesture and intent descriptions." },
  localBackup: { zh: "本地备份", en: "Local backup" },
  localBackupCopy: { zh: "浏览器会保留缓存，网络失败时可重传或导出 zip。", en: "Your browser keeps a cache for retry or zip export if the network fails." },
  researchUse: { zh: "研究用途", en: "Research use" },
  researchUseCopy: { zh: "数据用于分析自然手势与界面操作意图。", en: "Data is used to study natural gestures and interface-operation intent." },
  startAfterConsent: { zh: "同意后开始", en: "Start after consent" },
  startAfterConsentCopy: { zh: "确认说明后即可进入采集；没有开放截图时会提示联系研究员。", en: "After consent, you enter collection; if no screenshots are open, you will be told to contact the researcher." },
  usernamePlaceholder: { zh: "请输入用户名", en: "Enter your username" },
  usernameHelper: { zh: "可以复用之前使用过的用户名。", en: "You can reuse a previously used username." },
  collectionConsent: { zh: "采集说明", en: "Collection consent" },
  defaultConsentEn: { zh: "我了解本流程会录制约 4 秒手部视频。请根据每张界面截图，用自然手势表达你想完成的具体电脑操作；采集结束后需要完整填写必填问卷。数据会优先上传到研究服务器，同时保存在本机浏览器缓存中，并可导出 zip 备份交给研究员。", en: "I understand this flow records about 4 seconds of hand video. For each interface screenshot, I should naturally gesture the concrete computer action I intend to perform, and complete the required questionnaire at the end. Data is uploaded to the research server when possible, kept in browser cache, and can be exported as a zip backup for the researcher." },
  chooseLanguageStep: { zh: "选择语言", en: "Choose language" },
  enterUsernameStep: { zh: "输入用户名", en: "Enter username" },
  recordGesturesStep: { zh: "录制手势", en: "Record gestures" },
  reuseUser: { zh: "复用已有用户", en: "Reuse existing user" },
  reuseUserMessage: { zh: "该用户名已存在。如果这是你的用户名，请确认继续。", en: "This username already exists. Confirm if you want to continue with this user." },
  confirmReuse: { zh: "确认复用", en: "Confirm reuse" },
  reenter: { zh: "重新输入", en: "Re-enter" },
  usernameRequired: { zh: "请输入用户名。", en: "Please enter a username." },
  consentRequired: { zh: "请先确认采集说明。", en: "Please confirm the collection consent first." },
  startCollectionFailed: { zh: "暂时无法开始采集，请稍后再试。", en: "Collection cannot start right now. Please try again later." },
  noCollectableScreenshots: { zh: "当前没有开放采集的截图，请联系研究员开启截图后再开始。", en: "No screenshots are open for collection right now. Please contact the researcher before starting." },
  samplingMode: { zh: "采样方式", en: "Sampling Mode" },
  targetCount: { zh: "目标数量", en: "Target Count" },
  collecting: { zh: "采集进行中", en: "Collection In Progress" },
  targetScreenshot: { zh: "目标截图", en: "Target Screenshot" },
  gesturePlaceholder: { zh: "描述你的手势", en: "Describe your gesture" },
  intentPlaceholder: { zh: "描述你的意图", en: "Describe your intent" },
  recordAgainThreeSeconds: { zh: "重新录制 4 秒", en: "Record 4 Seconds Again" },
  recordThreeSeconds: { zh: "录制 4 秒", en: "Record 4 Seconds" },
  submitRecord: { zh: "提交本条采集", en: "Submit Record" },
  drawBboxHint: { zh: "视频完成后，在截图上的 16 宫格中选择一个或多个相关区域；可点全选，也可点整行或整列。", en: "After the video is captured, choose one or more relevant areas on the 16-cell screenshot grid; use Select All, row, or column buttons when helpful." },
  selectAllRegions: { zh: "全选区域", en: "Select All" },
  clearRegions: { zh: "清空选择", en: "Clear" },
  selectRow: { zh: "选第 {index} 行", en: "Select row {index}" },
  selectColumn: { zh: "选第 {index} 列", en: "Select column {index}" },
  targetRegionGrid: { zh: "目标区域 16 宫格", en: "Target Region 16-Cell Grid" },
  mediapipeLoading: { zh: "正在加载 MediaPipe 手部追踪...", en: "Loading MediaPipe hand tracking..." },
  cameraPreparing: { zh: "准备摄像头...", en: "Preparing camera..." },
  mediapipeReady: { zh: "MediaPipe 手部追踪已就绪", en: "MediaPipe hand tracking is ready" },
  mediapipeFailed: { zh: "MediaPipe 加载失败，请检查资源模式或网络连接", en: "MediaPipe failed to load. Check the asset mode or network connection." },
  cameraReady: { zh: "摄像头已就绪", en: "Camera ready" },
  cameraUnavailable: { zh: "摄像头不可用", en: "Camera unavailable" },
  cameraOpenFailed: { zh: "无法打开摄像头，请检查浏览器权限和 HTTPS 环境", en: "Cannot open the camera. Check browser permission and HTTPS." },
  recordingWarmup: { zh: "请看目标截图；准备好后点击开始。", en: "Review the target screenshot. Press start when you are ready." },
  recordStep: { zh: "录制", en: "Record" },
  describeStep: { zh: "描述", en: "Describe" },
  submitStep: { zh: "提交", en: "Submit" },
  localBackupReady: { zh: "本地备份已就绪", en: "Local backup ready" },
  progressRecordPrefix: { zh: "第", en: "Record" },
  progressRecordOf: { zh: "条，共", en: "of" },
  progressSkipped: { zh: "已跳过", en: "Skipped" },
  startGestureNow: { zh: "开始采集", en: "Start Gesture" },
  autoRecordingHint: { zh: "倒计时结束后，请自然完成你的手势", en: "When the countdown ends, perform your gesture naturally." },
  countdownPrefix: { zh: "倒计时", en: "Countdown" },
  recordingThreeSeconds: { zh: "正在录制 4 秒", en: "Recording 4 seconds" },
  recordingUnsupported: { zh: "当前浏览器不支持录制镜像视频，请更换浏览器后重试。", en: "This browser cannot record mirrored video. Please try another browser." },
  videoRecorded: { zh: "视频已录制，可提交", en: "Video recorded. Ready to submit." },
  playbackPreview: { zh: "录制回放", en: "Recording Playback" },
  confirmVideo: { zh: "确认视频，继续填写描述", en: "Confirm Video and Continue" },
  backToVideoReview: { zh: "返回确认视频", en: "Back to Video Review" },
  describeGestureIntent: { zh: "填写手势与意图", en: "Describe Gesture and Intent" },
  describeStepNote: { zh: "请根据刚才确认的视频，用自然语言描述你的手势和想完成的操作。", en: "Based on the video you just confirmed, describe your gesture and intended action in natural language." },
  handMissingAfterRecord: { zh: "未检测到手，请重新录制", en: "No hand detected. Please record again." },
  handDetected: { zh: "已检测到手", en: "Hand detected" },
  waitingHandDetection: { zh: "等待手部检测", en: "Waiting for hand detection" },
  bboxRequired: { zh: "请在目标截图 16 宫格中至少选择一个相关区域", en: "Please choose at least one relevant area from the target screenshot 16-cell grid." },
  gestureIntentRequired: { zh: "请填写手势描述和意图描述", en: "Please enter both gesture and intent descriptions." },
  submitFailed: { zh: "提交失败", en: "Submission failed" },
  serverUploadSavedLocal: { zh: "线上提交失败，已保留本地备份，可在复核页重试上传或下载 zip。", en: "Server upload failed. A local backup was kept for retry or zip export from the review page." },
  submittingRecord: { zh: "正在提交...", en: "Submitting..." },
  skipCurrentScreenshot: { zh: "跳过当前截图", en: "Skip Current Screenshot" },
  skippingScreenshot: { zh: "正在跳过...", en: "Skipping..." },
  skipFailed: { zh: "跳过失败，请稍后重试。", en: "Skip failed. Please try again." },
  stopCollection: { zh: "停止采集", en: "Stop Collection" },
  stopCollectionConfirmTitle: { zh: "确认停止采集？", en: "Stop Collection?" },
  stopCollectionConfirmMessage: { zh: "当前未提交的视频和文字会被丢弃；剩余截图会被标记为跳过；此前已提交的记录会保留。之后将进入问卷或复核。", en: "Current unsubmitted video and text will be discarded. Remaining screenshots will be skipped. Previously submitted records will be kept. You will continue to the questionnaire or review." },
  stopCollectionConfirmAction: { zh: "停止并丢弃当前条", en: "Stop and discard current item" },
  stoppingCollection: { zh: "正在停止...", en: "Stopping..." },
  stopCollectionDone: { zh: "已停止采集并跳过剩余截图。", en: "Collection stopped. Remaining screenshots were skipped." },
  stopCollectionFailed: { zh: "停止采集失败，请稍后重试。", en: "Stop collection failed. Please try again." },
  localCacheFailed: { zh: "本地备份写入失败，本次会继续尝试线上提交。", en: "Local backup failed. This submission will still be uploaded." },
  localCacheBlockingFailed: { zh: "本地备份写入失败。继续前请重试或检查浏览器存储空间。", en: "Local backup failed. Please retry or check browser storage before continuing." },
  loadingQuestionnaire: { zh: "正在加载问卷...", en: "Loading questionnaire..." },
  questionnaireUnavailable: { zh: "暂时没有可填写的问卷，已进入提交复核。", en: "No questionnaire is available right now. Review your submission instead." },
  questionnaireRequiredMissing: { zh: "请完成必填问卷题目", en: "Please complete the required questionnaire fields." },
  loadingReview: { zh: "正在加载复核内容...", en: "Loading review..." },
  reviewUnavailable: { zh: "暂时无法加载复核内容，请稍后重试。", en: "Cannot load review right now. Please try again later." },
  collectionComplete: { zh: "采集完成", en: "Collection Complete" },
  submissionReceipt: { zh: "提交收据", en: "Submission Receipt" },
  submittedCount: { zh: "已提交", en: "submitted" },
  pendingUploadCount: { zh: "待上传", en: "pending upload" },
  zipBackupAvailable: { zh: "zip 备份可下载", en: "Zip backup available" },
  syncedStatus: { zh: "已同步", en: "Synced" },
  pendingUploadStatus: { zh: "待上传", en: "Pending upload" },
  collectionReviewNote: { zh: "你已经完成当前 session，可以在下方复核提交内容，并下载本地 zip 备份交给研究员。", en: "You have completed this session. Review your submissions below and download a local zip backup for the researcher." },
  emptyReviewRecords: { zh: "当前 session 没有可复核的提交记录。", en: "No submitted records are available for this session." },
  reviewDeleteTitle: { zh: "删除这条记录？", en: "Delete this record?" },
  reviewDeleteMessage: { zh: "这条视频和描述会从本次复核、最终提交和 zip 备份中移除。你可以立即补录同一张截图；如果不补录，最终记录数可能少于目标数量。", en: "This video and description will be removed from this review, final submission, and zip backup. You can record the same screenshot again now; without a replacement, the final count may be lower than the target." },
  reviewDeleteOnly: { zh: "仅删除", en: "Delete Only" },
  reviewDeleteAndRetake: { zh: "删除并补录", en: "Delete and Retake" },
  reviewRecordDeleted: { zh: "记录已从本次复核中移除", en: "Record removed from this review" },
  reviewDeleteLocalFailed: { zh: "本地记录删除失败，请重试或检查浏览器存储。", en: "Local record deletion failed. Please retry or check browser storage." },
  reviewDeleteServerFailed: { zh: "服务端记录删除失败，请稍后重试。", en: "Server record deletion failed. Please try again." },
  retryLocalUpload: { zh: "重试上传本地缓存", en: "Retry Local Uploads" },
  downloadZipBackup: { zh: "下载本地 zip 备份", en: "Download Zip Backup" },
  confirmAndUpload: { zh: "确认并上传", en: "Confirm and Upload" },
  finalSubmitDone: { zh: "最终提交已完成", en: "Final submission complete" },
  uploadOriginalVideo: { zh: "上传原视频", en: "Upload Original Video" },
  uploadOriginalVideoNote: { zh: "保存你看到的镜像视频，不包含 MediaPipe 覆盖层。", en: "Save the mirrored video you reviewed, without the MediaPipe overlay." },
  uploadHandCropVideo: { zh: "上传手部附近视频", en: "Upload Hand Crop Video" },
  uploadHandCropVideoNote: { zh: "上传自动生成的手部附近画面版本。", en: "Upload the automatically prepared hand-area video." },
  uploadLandmarksJson: { zh: "上传 21 点 JSON（不推荐）", en: "Upload 21 Points JSON" },
  uploadLandmarksJsonNote: { zh: "只上传手部关键点，不上传视频画面；部分评测不可用。", en: "Only upload hand landmarks, not video frames; some evaluations cannot use it." },
  landmarksOnlyRecord: { zh: "21 点数据记录", en: "21-point data record" },
  landmarksOnlyRecordNote: { zh: "该选择不会上传视频画面。", en: "This choice does not upload video frames." },
  crossEvaluationTitle: { zh: "交叉评估", en: "Cross Evaluation" },
  crossEvaluationProgress: { zh: "第 {index} 条交叉评估", en: "Cross evaluation {index}" },
  crossEvaluationScreenshot: { zh: "他人看到的截图", en: "Screenshot shown to another participant" },
  crossEvaluationScreenshotAlt: { zh: "交叉评估源截图", en: "Cross-evaluation source screenshot" },
  crossEvaluationVideo: { zh: "他人的手势视频", en: "Another participant's gesture video" },
  crossEvaluationPrompt: { zh: "描述你看到的手势", en: "Describe what you see" },
  crossEvaluationNote: { zh: "请根据截图和视频，用自己的话描述手势，并猜测对方想完成的操作。", en: "Use the screenshot and video to describe the gesture and guess the intended action." },
  crossEvaluationGesturePlaceholder: { zh: "你看到的手势是什么？", en: "What gesture do you see?" },
  crossEvaluationIntentPlaceholder: { zh: "你猜测对方想做什么？", en: "What do you think the person intended?" },
  crossEvaluationRequired: { zh: "请填写手势描述和意图猜测。", en: "Please describe the gesture and guess the intent." },
  submitCrossEvaluation: { zh: "提交评估", en: "Submit Evaluation" },
  submittingCrossEvaluation: { zh: "正在提交评估...", en: "Submitting Evaluation..." },
  skipCrossEvaluation: { zh: "跳过评估", en: "Skip Evaluation" },
  skippingCrossEvaluation: { zh: "正在跳过评估...", en: "Skipping Evaluation..." },
  crossEvaluationSubmitFailed: { zh: "交叉评估提交失败", en: "Cross evaluation submission failed" },
  crossEvaluationSkipFailed: { zh: "交叉评估跳过失败", en: "Cross evaluation skip failed" },
  localZipGenerated: { zh: "本地 zip 已生成", en: "Local zip generated" },
  zipFailed: { zh: "生成 zip 失败", en: "Failed to generate zip" },
  retryFailed: { zh: "重传失败", en: "Retry failed" },
  retryUploadDone: { zh: "已尝试重传", en: "Retry complete" },
  synced: { zh: "成功", en: "synced" },
  skipped: { zh: "跳过", en: "skipped" },
  recordId: { zh: "记录 ID", en: "Record ID" },
  quality: { zh: "质量", en: "Quality" },
  retake: { zh: "重录", en: "Retake" },
  questionnaire: { zh: "问卷", en: "Questionnaire" },
  submitQuestionnaire: { zh: "提交问卷", en: "Submit Questionnaire" },
  addQuestion: { zh: "新增题目", en: "New Question" },
  chineseQuestion: { zh: "中文题目", en: "Chinese Label" },
  englishQuestion: { zh: "英文题目", en: "English Label" },
  questionType: { zh: "题型", en: "Question Type" },
  singleChoice: { zh: "单选", en: "Single Choice" },
  multiChoice: { zh: "多选", en: "Multiple Choice" },
  text: { zh: "文本", en: "Text" },
  required: { zh: "必填", en: "Required" },
  activeDisplay: { zh: "激活展示", en: "Active" },
  includeAfterCreate: { zh: "创建后加入问卷", en: "Include after creation" },
  addQuestionButton: { zh: "添加题目", en: "Add Question" },
  includedQuestions: { zh: "已加入题目", en: "Included Questions" },
  currentLanguage: { zh: "当前语言：", en: "Current language: " },
  chinese: { zh: "中文", en: "Chinese" },
  english: { zh: "English", en: "English" },
  provideChinese: { zh: "中文提供", en: "Use Chinese" },
  provideEnglish: { zh: "英文提供", en: "Use English" },
  question: { zh: "题目", en: "Question" },
  display: { zh: "展示", en: "Display" },
  active: { zh: "激活", en: "Active" },
  disabled: { zh: "停用", en: "Disabled" },
  action: { zh: "操作", en: "Actions" },
  edit: { zh: "编辑", en: "Edit" },
  remove: { zh: "移除", en: "Remove" },
  candidateBank: { zh: "候选题库", en: "Candidate Bank" },
  include: { zh: "加入", en: "Include" },
  editQuestion: { zh: "编辑题目", en: "Edit Question" },
  helpText: { zh: "帮助文本", en: "Help Text" },
  optionJson: { zh: "选项 JSON", en: "Options JSON" },
  evaluateRuns: { zh: "评测记录", en: "Evaluation Runs" },
  newEvaluation: { zh: "新建评测", en: "New Evaluation" },
  runId: { zh: "运行 ID", en: "Run ID" },
  status: { zh: "状态", en: "Status" },
  targetModelCount: { zh: "目标模型数", en: "Targets" },
  mode: { zh: "模式", en: "Mode" },
  modeCount: { zh: "模式数", en: "Modes" },
  judge: { zh: "裁判", en: "Judge" },
  scope: { zh: "范围", en: "Scope" },
  resultCount: { zh: "结果数", en: "Results" },
  failedTargets: { zh: "失败目标", en: "Failed Targets" },
  failureReason: { zh: "失败原因", en: "Failure Reason" },
  noFailureReason: { zh: "未返回具体失败原因", en: "No failure reason returned" },
  detail: { zh: "详情", en: "Detail" },
  createdAt: { zh: "创建时间", en: "Created" },
  completedAt: { zh: "完成时间", en: "Completed" },
  allData: { zh: "全部数据", en: "All Data" },
  scopeScreenshotsGestures: { zh: "{screenshots} 张截图 / {gestures} 条手势", en: "{screenshots} screenshots / {gestures} gestures" },
  viewAllRuns: { zh: "查看所有评测记录", en: "View Evaluation Runs" },
  defaultEvalTargetsNote: {
    zh: "已默认加入本轮计划评测模型；Qwen 使用视频直传，Gemini 使用原生视频输入，Gemma 使用视频抽帧输入。OpenRouter-only 会将目标模型映射到 OpenRouter，裁判保持当前 DeepSeek 配置。",
    en: "The planned evaluation targets are preloaded. Qwen receives video directly, Gemini receives native video input, and Gemma receives sampled video frames. OpenRouter-only maps target models through OpenRouter and keeps the current DeepSeek judge.",
  },
  globalEvalConfig: { zh: "全局评测配置", en: "Global Evaluation Config" },
  targetModels: { zh: "目标模型", en: "Target Models" },
  loadDefaultModelsFailed: { zh: "加载默认模型配置失败", en: "Failed to load default model configuration" },
  targetProvider: { zh: "目标模型提供方", en: "Target Provider" },
  targetModel: { zh: "目标模型", en: "Target Model" },
  judgeProvider: { zh: "裁判提供方", en: "Judge Provider" },
  judgeModel: { zh: "裁判模型", en: "Judge Model" },
  evaluationMode: { zh: "评测模式", en: "Evaluation Modes" },
  targetList: { zh: "目标模型列表", en: "Target List" },
  editProviderKey: { zh: "编辑密钥", en: "Edit Key" },
  add: { zh: "加入", en: "Add" },
  delete: { zh: "删除", en: "Delete" },
  chooseScreenshots: { zh: "选择截图", en: "Select Screenshots" },
  startEvaluation: { zh: "开始评测", en: "Start Evaluation" },
  evaluationScreenshotSearch: { zh: "搜索截图 ID、系统、来源、意图或备注", en: "Search screenshot ID, system, source, intent, or notes" },
  selectedScreenshotsCount: { zh: "已选截图 {count}", en: "Selected screenshots {count}" },
  gestureRecordsCount: { zh: "手势记录 {count}", en: "Gesture records {count}" },
  targetModelsCount: { zh: "目标模型 {count}", en: "Target models {count}" },
  modesCount: { zh: "模式 {count}", en: "Modes {count}" },
  visibleScreenshotsCount: { zh: "当前显示 {count} 张截图", en: "{count} screenshots visible" },
  screenshot: { zh: "截图", en: "Screenshot" },
  openOriginal: { zh: "打开原图", en: "Open Original" },
  thumbnailLoadFailed: { zh: "缩略图加载失败", en: "Thumbnail failed to load" },
  screenshotId: { zh: "截图 ID", en: "Screenshot ID" },
  system: { zh: "系统", en: "System" },
  source: { zh: "来源", en: "Source" },
  gestureCount: { zh: "手势数", en: "Gestures" },
  evaluationDetail: { zh: "评测详情：", en: "Evaluation Detail: " },
  exportCoreResults: { zh: "导出核心结果", en: "Export Core Results" },
  exportReport: { zh: "导出报告", en: "Export Report" },
  totalResults: { zh: "总结果数", en: "Total Results" },
  aggregateResults: { zh: "聚合结果", en: "Aggregate Results" },
  sampleCount: { zh: "样本数", en: "Samples" },
  failedCalls: { zh: "失败调用", en: "Failed Calls" },
  targetResultDetails: { zh: "目标结果明细", en: "Target Result Details" },
  selectTargetModel: { zh: "选择目标模型", en: "Select target model" },
  coreIntent: { zh: "核心意图", en: "Core Intent" },
  groundTruthGesture: { zh: "真实手势", en: "Ground Truth Gesture" },
  groundTruthIntent: { zh: "真实意图", en: "Ground Truth Intent" },
  predictedGesture: { zh: "预测手势", en: "Predicted Gesture" },
  predictedIntent: { zh: "预测意图", en: "Predicted Intent" },
  score: { zh: "评分", en: "Score" },
  recordsSearch: { zh: "搜索截图 ID、系统、来源或备注", en: "Search screenshot ID, system, source, or notes" },
  preview: { zh: "预览", en: "Preview" },
  collectionEnabled: { zh: "开放采集", en: "Collection Open" },
  yes: { zh: "是", en: "Yes" },
  no: { zh: "否", en: "No" },
  screenshotDetail: { zh: "截图详情", en: "Screenshot Detail" },
  generator: { zh: "生成器", en: "Generator" },
  uiCategories: { zh: "UI 分类", en: "UI Categories" },
  personCategories: { zh: "人物分类", en: "Person Categories" },
  notes: { zh: "备注", en: "Notes" },
  user: { zh: "用户", en: "User" },
  video: { zh: "视频", en: "Video" },
  gestureDescription: { zh: "手势描述", en: "Gesture Description" },
  intentDescription: { zh: "意图描述", en: "Intent Description" },
  fillCoreIntent: { zh: "填写截图核心意图", en: "Enter screenshot core intent" },
  screenshotInfoSaved: { zh: "已保存截图信息", en: "Screenshot information saved" },
  name: { zh: "名称", en: "Name" },
  userId: { zh: "用户 ID", en: "User ID" },
  registeredAt: { zh: "注册时间", en: "First login time" },
  screenshotTotal: { zh: "截图数", en: "Screenshots" },
  screenshotCount: { zh: "截图数", en: "Screenshots" },
  questionnaireCount: { zh: "问卷数", en: "Questionnaires" },
  sourceNote: { zh: "来源备注", en: "Source Note" },
  userManagement: { zh: "用户管理", en: "Users" },
  userDetail: { zh: "用户详情", en: "User Detail" },
  deleteUser: { zh: "删除用户", en: "Delete User" },
  deleteUserConfirm: { zh: "删除该用户后，关联的手势记录、问卷回答和采集 session 会一起删除。", en: "Deleting this user also deletes their gesture records, questionnaire responses, and collection sessions." },
  userDeleted: { zh: "用户已删除", en: "User deleted" },
  deleteUserFailed: { zh: "删除用户失败", en: "Failed to delete user" },
  deleteRecord: { zh: "删除记录", en: "Delete Record" },
  deleteRecordConfirm: { zh: "删除该视频记录后，它将不再出现在采集记录和评测数据中。", en: "Deleting this video record removes it from collection records and evaluation data." },
  recordDeleted: { zh: "记录已删除", en: "Record deleted" },
  deleteRecordFailed: { zh: "删除记录失败", en: "Failed to delete record" },
  deleteScreenshot: { zh: "删除截图", en: "Delete Screenshot" },
  deleteScreenshotConfirm: { zh: "删除该截图后，关联的采集记录也会一起删除。", en: "Deleting this screenshot also deletes its related collection records." },
  screenshotDeleted: { zh: "截图已删除", en: "Screenshot deleted" },
  deleteScreenshotFailed: { zh: "删除截图失败", en: "Failed to delete screenshot" },
  responseId: { zh: "回答 ID", en: "Response ID" },
  updatedAt: { zh: "更新时间", en: "Updated" },
  answer: { zh: "答案", en: "Answer" },
  inputTargetModel: { zh: "请输入目标模型", en: "Please enter a target model" },
  targetExists: { zh: "目标模型已存在", en: "Target already exists" },
  evalCreated: { zh: "评测已创建：", en: "Evaluation created: " },
  detailLoadFailed: { zh: "加载评测详情失败", en: "Failed to load evaluation detail" },
  targetLoadFailed: { zh: "加载目标详情失败", en: "Failed to load target detail" },
  questionSaved: { zh: "题目已保存", en: "Question saved" },
  questionAdded: { zh: "题目已添加", en: "Question added" },
  collectionAnalysis: { zh: "采集分析", en: "Collection Analysis" },
  collectionConfig: { zh: "采集界面配置", en: "Collection Page Configuration" },
  saveConfig: { zh: "保存配置", en: "Save Configuration" },
  packageImport: { zh: "采集包导入", en: "Collection Package Import" },
  importZip: { zh: "导入 zip", en: "Import zip" },
  coverageGap: { zh: "覆盖缺口", en: "Coverage Gap" },
  openScreenshots: { zh: "开放截图", en: "Open Screenshots" },
  coveredScreenshots: { zh: "达标截图", en: "Covered Screenshots" },
  qualityRisk: { zh: "质量风险", en: "Quality Risk" },
  replacedRecords: { zh: "重录替换", en: "Retakes Replaced" },
  activeRecords: { zh: "Active 记录", en: "Active Records" },
  samplingStrategy: { zh: "采样策略", en: "Sampling Strategy" },
  coverageGapFirst: { zh: "缺口优先", en: "Coverage gap first" },
  sequentialSampling: { zh: "顺序采样", en: "Sequential" },
  randomSampling: { zh: "随机采样", en: "Random" },
  sessionTargetCount: { zh: "每个 session 条数", en: "Records per session" },
  coverageTargetUsers: { zh: "每张截图目标用户数", en: "Target users per screenshot" },
  uploadTiming: { zh: "上传时机", en: "Upload timing" },
  uploadTimingFinalReview: { zh: "最终复核统一上传", en: "Upload at final review" },
  uploadTimingPerRecord: { zh: "每条采集后上传", en: "Upload after each record" },
  allowedUploadRepresentations: { zh: "允许上传形态", en: "Allowed upload formats" },
  consentText: { zh: "采集同意说明", en: "Collection consent text" },
  consentTextZh: { zh: "中文采集同意说明", en: "Chinese collection consent text" },
  consentTextEn: { zh: "英文采集同意说明", en: "English collection consent text" },
  activeUserCount: { zh: "不同用户", en: "Distinct Users" },
  distanceToTarget: { zh: "距达标", en: "Gap to Target" },
  screenshotCollectionDetail: { zh: "截图采集详情", en: "Screenshot Collection Detail" },
  coverageTarget: { zh: "覆盖目标", en: "Coverage Target" },
  targetBox: { zh: "目标框", en: "Target Box" },
  videoMetadata: { zh: "视频元数据", en: "Video Metadata" },
  created: { zh: "创建时间", en: "Created" },
  reportStarted: { zh: "报告开始", en: "Report Started" },
  reportEnded: { zh: "报告结束", en: "Report Ended" },
  reportLatency: { zh: "报告耗时", en: "Report Duration" },
  screenshotScope: { zh: "截图范围", en: "Screenshot Scope" },
  gestureScope: { zh: "手势范围", en: "Gesture Scope" },
  screenshotUnit: { zh: "张", en: "screenshots" },
  gestureUnit: { zh: "条", en: "gestures" },
  all: { zh: "全部", en: "All" },
  loading: { zh: "正在加载...", en: "Loading..." },
  retry: { zh: "重试", en: "Retry" },
  loadingCollectionAnalysis: { zh: "正在加载采集分析...", en: "Loading collection analysis..." },
  collectionAnalysisLoadFailed: { zh: "加载采集分析失败", en: "Failed to load collection analysis" },
  screenshotDetailLoadFailed: { zh: "加载截图详情失败", en: "Failed to load screenshot detail" },
  previewFailed: { zh: "预览失败", en: "Preview failed" },
  importFailed: { zh: "导入失败", en: "Import failed" },
  importComplete: { zh: "导入完成：{imported} 条，跳过 {skipped} 条", en: "Import complete: {imported} imported, {skipped} skipped" },
  packagePreviewTitle: { zh: "预检：记录 {records} 条，截图 {screenshots} 个，问题 {issues} 项", en: "Preview: {records} records, {screenshots} screenshots, {issues} issues" },
  saveFailed: { zh: "保存失败", en: "Save failed" },
  collectionConfigSaved: { zh: "采集配置已保存", en: "Collection configuration saved" },
  exportCsv: { zh: "导出 CSV", en: "Export CSV" },
  exportJson: { zh: "导出 JSON", en: "Export JSON" },
  qualityWarning: { zh: "质量 warning", en: "Quality warnings" },
  qualityFlags: { zh: "质量 flags", en: "Quality flags" },
  dashboardLoadFailed: { zh: "加载 Dashboard 失败", en: "Failed to load Dashboard" },
  providerSettingsLoadFailed: { zh: "加载 Provider 设置失败", en: "Failed to load Provider settings" },
  providerSettingsSaveFailed: { zh: "保存 Provider 设置失败", en: "Failed to save Provider settings" },
  loadingDashboard: { zh: "正在加载 Dashboard...", en: "Loading Dashboard..." },
  cloudflareTunnel: { zh: "Cloudflare Tunnel", en: "Cloudflare Tunnel" },
  cloudflareInstalled: { zh: "已安装", en: "Installed" },
  cloudflareMissing: { zh: "未安装 cloudflared", en: "cloudflared not installed" },
  cloudflareRunning: { zh: "运行中", en: "Running" },
  cloudflareStopped: { zh: "未运行", en: "Stopped" },
  cloudflareManaged: { zh: "Admin 管理", en: "Managed by Admin" },
  cloudflareExternal: { zh: "外部进程", en: "External process" },
  cloudflareLocalTarget: { zh: "本地目标", en: "Local target" },
  cloudflarePublicUrl: { zh: "公网地址", en: "Public URL" },
  cloudflareCollectLink: { zh: "采集链接", en: "Collect link" },
  cloudflareAdminLink: { zh: "管理链接", en: "Admin link" },
  cloudflareStart: { zh: "启动隧道", en: "Start tunnel" },
  cloudflareStop: { zh: "关闭隧道", en: "Stop tunnel" },
  cloudflareRefresh: { zh: "刷新状态", en: "Refresh" },
  cloudflareCopyCollect: { zh: "复制 /collect", en: "Copy /collect" },
  cloudflareCopyAdmin: { zh: "复制 /admin", en: "Copy /admin" },
  cloudflareStartFailed: { zh: "启动 Cloudflare 隧道失败", en: "Failed to start Cloudflare tunnel" },
  cloudflareStopFailed: { zh: "关闭 Cloudflare 隧道失败", en: "Failed to stop Cloudflare tunnel" },
  cloudflareStatusFailed: { zh: "读取 Cloudflare 状态失败", en: "Failed to load Cloudflare status" },
  cloudflareStarted: { zh: "Cloudflare 隧道已启动", en: "Cloudflare tunnel started" },
  cloudflareStoppedMessage: { zh: "Cloudflare 隧道已关闭", en: "Cloudflare tunnel stopped" },
  cloudflareCopied: { zh: "链接已复制", en: "Link copied" },
  cloudflareInstallHint: { zh: "请先安装 cloudflared，或继续使用终端手动启动。", en: "Install cloudflared first, or keep using a manually started terminal tunnel." },
  screenshotListLoadFailed: { zh: "加载截图列表失败", en: "Failed to load screenshots" },
  loadingScreenshotList: { zh: "正在加载截图列表...", en: "Loading screenshots..." },
  evaluationCreateFailed: { zh: "创建评测失败", en: "Failed to create evaluation" },
  loadingEvaluationData: { zh: "正在加载评测数据...", en: "Loading evaluation data..." },
  loadingEvaluationDetail: { zh: "正在加载评测详情...", en: "Loading evaluation detail..." },
  loadingTargetDetail: { zh: "正在加载目标详情...", en: "Loading target detail..." },
  evaluationRunsLoadFailed: { zh: "加载评测记录失败", en: "Failed to load evaluation runs" },
  loadingEvaluationRuns: { zh: "正在加载评测记录...", en: "Loading evaluation runs..." },
  evaluationLiveProgress: { zh: "评测实时进度", en: "Live Evaluation Progress" },
  loadingEvaluationProgress: { zh: "正在加载评测进度...", en: "Loading evaluation progress..." },
  evaluationProgressLoadFailed: { zh: "加载评测进度失败", en: "Failed to load evaluation progress" },
  currentTarget: { zh: "当前目标", en: "Current Target" },
  completedTargets: { zh: "已完成目标", en: "Completed Targets" },
  skippedResults: { zh: "跳过结果", en: "Skipped Results" },
  callCount: { zh: "调用数", en: "Calls" },
  openDetail: { zh: "打开详情", en: "Open Detail" },
  questionnaireConfigLoadFailed: { zh: "加载问卷配置失败", en: "Failed to load questionnaire configuration" },
  questionSaveFailed: { zh: "保存题目失败", en: "Failed to save question" },
  questionAddFailed: { zh: "添加题目失败", en: "Failed to add question" },
  questionStatusUpdateFailed: { zh: "更新题目状态失败", en: "Failed to update question status" },
  questionnaireLanguageSwitchFailed: { zh: "切换问卷语言失败", en: "Failed to switch questionnaire language" },
  loadingQuestionnaireConfig: { zh: "正在加载问卷配置...", en: "Loading questionnaire configuration..." },
  includeQuestionnaire: { zh: "加入问卷", en: "Include in questionnaire" },
  collectionRecordsLoadFailed: { zh: "加载采集记录失败", en: "Failed to load collection records" },
  loadingCollectionRecords: { zh: "正在加载采集记录...", en: "Loading collection records..." },
  screenshotInfoSaveFailed: { zh: "保存截图信息失败", en: "Failed to save screenshot information" },
  usersLoadFailed: { zh: "加载用户列表失败", en: "Failed to load users" },
  userDetailLoadFailed: { zh: "加载用户详情失败", en: "Failed to load user detail" },
  loadingUsers: { zh: "正在加载用户列表...", en: "Loading users..." },
  localSessionMissingZip: { zh: "本地采集 session 不存在，无法生成 zip", en: "Local collection session is missing; cannot generate zip" },
  localRecordsMissing: { zh: "本地没有可导出的采集记录", en: "No local collection records are available for export" },
  localSessionMissing: { zh: "本地采集 session 不存在", en: "Local collection session is missing" },
  questionnaireToZh: { zh: "问卷已切换为中文", en: "Questionnaire switched to Chinese" },
  questionnaireToEn: { zh: "问卷已切换为英文", en: "Questionnaire switched to English" },
  invalidOptionsJson: { zh: "选项 JSON 无效：", en: "Invalid options JSON: " },
  completed: { zh: "completed", en: "completed" },
  failed: { zh: "failed", en: "failed" },
  running: { zh: "running", en: "running" },
  queued: { zh: "queued", en: "queued" },
  gestureComparison: { zh: "手势对比", en: "Gesture Comparison" },
  intentComparison: { zh: "意图对比", en: "Intent Comparison" },
  groundTruthShort: { zh: "真实：", en: "GT: " },
  predictedShort: { zh: "预测：", en: "Pred: " },
};

const reverse = new Map<string, string>();
const forward = new Map<string, string>();

for (const item of Object.values(exact)) {
  forward.set(item.zh, item.en);
  reverse.set(item.en, item.zh);
}

const dynamicRules: Array<{
  from: Language;
  pattern: RegExp;
  replace: (match: RegExpMatchArray) => string;
}> = [
  { from: "zh", pattern: /^已选截图\s+(\d+)$/, replace: (m) => `Selected screenshots ${m[1]}` },
  { from: "en", pattern: /^Selected screenshots\s+(\d+)$/, replace: (m) => `已选截图 ${m[1]}` },
  { from: "zh", pattern: /^手势记录\s+(\d+)$/, replace: (m) => `Gesture records ${m[1]}` },
  { from: "en", pattern: /^Gesture records\s+(\d+)$/, replace: (m) => `手势记录 ${m[1]}` },
  { from: "zh", pattern: /^已加入\s+(\d+)$/, replace: (m) => `Added ${m[1]}` },
  { from: "en", pattern: /^Added\s+(\d+)$/, replace: (m) => `已加入 ${m[1]}` },
  { from: "zh", pattern: /^(\d+)\s+张截图\s+\/\s+(\d+)\s+条手势$/, replace: (m) => `${m[1]} screenshots / ${m[2]} gestures` },
  { from: "en", pattern: /^(\d+)\s+screenshots\s+\/\s+(\d+)\s+gestures$/, replace: (m) => `${m[1]} 张截图 / ${m[2]} 条手势` },
  { from: "zh", pattern: /^(\d+)\s+张$/, replace: (m) => `${m[1]} screenshots` },
  { from: "en", pattern: /^(\d+)\s+screenshots$/, replace: (m) => `${m[1]} 张` },
  { from: "zh", pattern: /^(\d+)\s+条$/, replace: (m) => `${m[1]} gestures` },
  { from: "en", pattern: /^(\d+)\s+gestures$/, replace: (m) => `${m[1]} 条` },
  { from: "zh", pattern: /^评测详情：(.+)$/, replace: (m) => `Evaluation Detail: ${m[1]}` },
  { from: "en", pattern: /^Evaluation Detail:\s+(.+)$/, replace: (m) => `评测详情：${m[1]}` },
  { from: "zh", pattern: /^保存位置：(.+)$/, replace: (m) => `Saved to: ${m[1]}` },
  { from: "en", pattern: /^Saved to:\s+(.+)$/, replace: (m) => `保存位置：${m[1]}` },
  { from: "zh", pattern: /^当前语言：(.+)$/, replace: (m) => `Current language: ${translateText(m[1])}` },
  { from: "en", pattern: /^Current language:\s+(.+)$/, replace: (m) => `当前语言：${translateText(m[1])}` },
  { from: "zh", pattern: /^评测已创建：(.+)$/, replace: (m) => `Evaluation created: ${m[1]}` },
  { from: "en", pattern: /^Evaluation created:\s+(.+)$/, replace: (m) => `评测已创建：${m[1]}` },
  { from: "zh", pattern: /^选项 JSON 无效：(.+)$/, replace: (m) => `Invalid options JSON: ${m[1]}` },
  { from: "en", pattern: /^Invalid options JSON:\s+(.+)$/, replace: (m) => `选项 JSON 无效：${m[1]}` },
  { from: "zh", pattern: /^导入完成：(\d+) 条，跳过 (\d+) 条$/, replace: (m) => `Import complete: ${m[1]} imported, ${m[2]} skipped` },
  { from: "en", pattern: /^Import complete:\s+(\d+) imported,\s+(\d+) skipped$/, replace: (m) => `导入完成：${m[1]} 条，跳过 ${m[2]} 条` },
  { from: "zh", pattern: /^预检：记录 (\d+) 条，截图 (\d+) 个，问题 (\d+) 项$/, replace: (m) => `Preview: ${m[1]} records, ${m[2]} screenshots, ${m[3]} issues` },
  { from: "en", pattern: /^Preview:\s+(\d+) records,\s+(\d+) screenshots,\s+(\d+) issues$/, replace: (m) => `预检：记录 ${m[1]} 条，截图 ${m[2]} 个，问题 ${m[3]} 项` },
];

export const languageOptions = computed(() => [
  { label: language.value === "en" ? "Chinese" : "中文", value: "zh" },
  { label: "English", value: "en" },
]);

export function setLanguage(value: Language) {
  language.value = value;
  safeStorage()?.setItem(STORAGE_KEY, value);
}

export function t(key: keyof typeof exact): string {
  return exact[key][language.value];
}

export function translateText(value: string): string {
  const leading = value.match(/^\s*/)?.[0] ?? "";
  const trailing = value.match(/\s*$/)?.[0] ?? "";
  const trimmed = value.trim();
  if (!trimmed) return value;
  const translated = language.value === "en" ? forward.get(trimmed) : reverse.get(trimmed);
  if (translated) return `${leading}${translated}${trailing}`;
  for (const rule of dynamicRules) {
    if (rule.from === (language.value === "en" ? "zh" : "en")) {
      const match = trimmed.match(rule.pattern);
      if (match) return `${leading}${rule.replace(match)}${trailing}`;
    }
  }
  return value;
}

export function translateDom(root: ParentNode = document.body) {
  translateTextNodes(root);
  translateAttributes(root);
}

export function assertNoChineseForEnglish(root: ParentNode = document.body) {
  if (language.value !== "en") return;
  const leaked = chineseTextSamples(root);
  if (leaked.length) {
    throw new Error(`Chinese text leaked in English UI: ${leaked.slice(0, 8).join(" | ")}`);
  }
}

function initialLanguage(): Language {
  const stored = safeStorage()?.getItem(STORAGE_KEY);
  return stored === "en" ? "en" : "zh";
}

function safeStorage(): Storage | undefined {
  try {
    if (typeof localStorage === "undefined" || typeof localStorage.getItem !== "function") {
      return undefined;
    }
    return localStorage;
  } catch {
    return undefined;
  }
}

function translateTextNodes(root: ParentNode) {
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
    acceptNode(node) {
      const parent = node.parentElement;
      if (!parent || ["SCRIPT", "STYLE", "CODE", "PRE"].includes(parent.tagName)) {
        return NodeFilter.FILTER_REJECT;
      }
      return node.textContent?.trim() ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT;
    },
  });
  const nodes: Text[] = [];
  while (walker.nextNode()) nodes.push(walker.currentNode as Text);
  for (const node of nodes) {
    const translated = translateText(node.textContent || "");
    if (translated !== node.textContent) node.textContent = translated;
  }
}

function translateAttributes(root: ParentNode) {
  const elements = root instanceof Element ? [root, ...Array.from(root.querySelectorAll("*"))] : Array.from(root.querySelectorAll("*"));
  for (const element of elements) {
    for (const attr of ["placeholder", "aria-label", "title"]) {
      const value = element.getAttribute(attr);
      if (!value) continue;
      const translated = translateText(value);
      if (translated !== value) element.setAttribute(attr, translated);
    }
  }
}

function chineseTextSamples(root: ParentNode): string[] {
  const samples: string[] = [];
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
    acceptNode(node) {
      const parent = node.parentElement;
      if (!parent || ["SCRIPT", "STYLE", "CODE", "PRE"].includes(parent.tagName)) {
        return NodeFilter.FILTER_REJECT;
      }
      return /\p{Script=Han}/u.test(node.textContent || "") ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT;
    },
  });
  while (walker.nextNode()) {
    const text = (walker.currentNode.textContent || "").trim();
    if (text) samples.push(text);
  }
  const elements = root instanceof Element ? [root, ...Array.from(root.querySelectorAll("*"))] : Array.from(root.querySelectorAll("*"));
  for (const element of elements) {
    for (const attr of ["placeholder", "aria-label", "title"]) {
      const value = element.getAttribute(attr);
      if (value && /\p{Script=Han}/u.test(value)) samples.push(`${attr}=${value}`);
    }
  }
  return samples;
}
