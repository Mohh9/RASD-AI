const arabic = {
  operations:"مراقبة المواقع", sites:"المواقع", latency:"زمن الاستدلال", fps:"معدل المعالجة",
  boxes:"الأجسام في الإطار", recording:"التسجيل", play:"تشغيل ومراقبة", stop:"إيقاف",
  open:"فتح مصدر", settings:"إعدادات الكشف", incidents:"سجل الحوادث",
  experimental:"نظام تجريبي لرصد الحريق والدخان", close:"إغلاق", source:"المصدر", upload:"رفع فيديو",
  webcam:"كاميرا الويب", rtsp:"كاميرا RTSP", samples:"مقاطع الاختبار", video:"ملف الفيديو",
  footage:"نوع اللقطات", unspecified:"غير محدد", real:"حقيقي", synthetic:"اصطناعي",
  monitor:"بدء المراقبة", confidence:"الحد الأدنى للثقة", frames:"الإطارات المتتالية المطلوبة",
  detail:"فحص التفاصيل في الصورة", detail_help:"يحلّل الصورة بتفاصيل أعلى. قد يقلّل سرعة المعالجة ويزيد التنبيهات الخاطئة.",
  apply_next:"تسري الإعدادات مع جلسة المراقبة التالية.", title:"راصد | مراقبة المواقع",
  idle:"بانتظار مصدر", ready:"جاهز", starting:"جارٍ الفتح", running:"المراقبة جارية", completed:"اكتمل التشغيل",
  stopped:"متوقف", error:"خطأ في المصدر", standby:"الكاشف المحلي في وضع الاستعداد",
  engine_ready:"الكاشف المحلي جاهز", unavailable:"الخدمة المحلية غير متاحة", external:"مصدر خارجي",
  live_session:"جلسة مراقبة", synthetic_footage:"لقطات اصطناعية", real_footage:"لقطات حقيقية",
  unspecified_footage:"نوع اللقطات غير محدد", no_incidents:"لا توجد حوادث مؤكدة في هذه الجلسة.",
  no_recordings:"لا توجد تسجيلات متاحة", no_preview:"لا توجد معاينة لهذه الكاميرا.",
  no_frame:"تعذّر قراءة الصورة من المصدر.", choose_camera:"اختر كاميرا من المواقع",
  opening:"جارٍ فتح المصدر…", camera_index:"رقم الكاميرا", rtsp_url:"عنوان RTSP",
  invalid_frames:"أدخل عدداً من ١ إلى ٣٠ للإطارات المتتالية.", choose_file:"اختر ملف فيديو.",
  invalid_request:"تحقّق من المصدر وإعدادات الكشف.", snapshot:"لقطة الحادث",
  preview:"معاينة الكاميرا المحددة", stream:"بث الكاميرا مع مربعات الكشف", smoke:"دخان", fire:"حريق",
  Riyadh:"الرياض", Dammam:"الدمام", Jeddah:"جدة", "Rawasi Metals":"مصانع رواسي المعادن",
  "Gulf Advanced Polymers":"لدائن الخليج المتقدمة", "Sahel Packaging":"تغليف الساحل",
  "Loading yard":"ساحة التحميل", "Fabrication hall":"صالة تشكيل المعادن",
  "Loading docks":"أرصفة التحميل", "Molding hall":"صالة قولبة البلاستيك",
  "Dispatch yard":"ساحة الشحن", "Converting hall":"صالة إنتاج العبوات",
  Exterior:"خارجية", Interior:"داخلية", "Normal conditions":"وضع طبيعي",
  "Smoke scene":"دخان مبكر", "Visible smoke":"دخان واضح", "Fire scene":"حريق مبكر", "Developed fire":"حريق متطور",
  "Post-extinguishing":"بعد الإطفاء", "Normal factory":"مصنع في وضع طبيعي",
  "Early smoke":"ظهور دخان مبكر", "Visible fire":"حريق ظاهر", "Wildfire field clip":"مقطع حريق ميداني",
};

const english = {
  operations:"Camera operations", sites:"Sites", latency:"Inference latency", fps:"Processing rate",
  boxes:"Boxes in frame", recording:"Recording", play:"Play & monitor", stop:"Stop",
  open:"Open source", settings:"Detection settings", incidents:"Incident log",
  experimental:"Experimental fire and smoke monitoring", close:"Close", source:"Source", upload:"Upload video",
  webcam:"Webcam", rtsp:"RTSP camera", samples:"Calibration and field clips", video:"Video file",
  footage:"Footage provenance", unspecified:"Unspecified", real:"Real-world", synthetic:"Synthetic",
  monitor:"Start monitoring", confidence:"Minimum detection confidence", frames:"Consecutive frames required",
  detail:"Inspect small details", detail_help:"Analyzes the image at finer detail. Can reduce speed and increase false alerts.",
  apply_next:"Settings apply to the next monitoring session.", title:"RASD | Camera Operations",
  idle:"Awaiting source", ready:"Ready", starting:"Opening", running:"Monitoring", completed:"Completed",
  stopped:"Stopped", error:"Source error", standby:"Local detector on standby", engine_ready:"Local detector ready",
  unavailable:"Local service unavailable", external:"External source", live_session:"Monitoring session",
  synthetic_footage:"Synthetic footage", real_footage:"Real-world footage", unspecified_footage:"Provenance unspecified",
  no_incidents:"No confirmed incidents in this session.", no_recordings:"No recordings available",
  no_preview:"No preview available for this camera.", no_frame:"The source could not provide a frame.",
  choose_camera:"Choose a site camera", opening:"Opening source…", camera_index:"Camera index",
  rtsp_url:"RTSP URL", invalid_frames:"Enter 1 to 30 confirmation frames.", choose_file:"Choose a video file.",
  invalid_request:"Check the source and detection settings.", snapshot:"Detection snapshot",
  preview:"Still preview of the selected site camera", stream:"Camera footage with detection boxes",
  smoke:"Smoke", fire:"Fire",
};

let language = "ar";
try { if (localStorage.getItem("rasd.language") === "en") language = "en"; } catch { /* optional persistence */ }

export const isArabic = () => language === "ar";
export const t = key => (isArabic() ? arabic : english)[key] ?? key;
export const number = (value, digits = 0) => new Intl.NumberFormat(
  isArabic() ? "ar-SA" : "en", {minimumFractionDigits:digits, maximumFractionDigits:digits},
).format(value);
export const percent = value => new Intl.NumberFormat(isArabic() ? "ar-SA" : "en", {
  style:"percent", maximumFractionDigits:0,
}).format(value);
export const dateTime = value => new Date(value).toLocaleTimeString(isArabic() ? "ar-SA" : "en");

export function applyLanguage(toggle = false) {
  if (toggle) {
    language = isArabic() ? "en" : "ar";
    try { localStorage.setItem("rasd.language", language); } catch { /* optional persistence */ }
  }
  document.documentElement.lang = language;
  document.documentElement.dir = isArabic() ? "rtl" : "ltr";
  document.title = t("title");
  for (const node of document.querySelectorAll("[data-i18n]")) node.textContent = t(node.dataset.i18n);
  document.getElementById("language").textContent = isArabic() ? "English" : "العربية";
  document.getElementById("language").lang = isArabic() ? "en" : "ar";
  document.getElementById("preview").alt = t("preview");
  document.getElementById("stream").alt = t("stream");
}
