const paths = {
  monitor: '<rect x="3" y="4" width="18" height="13" rx="2"/><path d="M8 21h8m-4-4v4"/>',
  camera: '<rect x="3" y="6" width="13" height="12" rx="2"/><path d="m16 10 5-3v10l-5-3"/>',
  bell: '<path d="M18 8a6 6 0 0 0-12 0c0 7-3 8-3 8h18s-3-1-3-8m-7 12a2 2 0 0 0 2 0"/>',
  settings: '<path d="M4 6h16M4 12h16M4 18h16"/><circle cx="8" cy="6" r="2" fill="white"/><circle cx="16" cy="12" r="2" fill="white"/><circle cx="10" cy="18" r="2" fill="white"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  upload: '<path d="M12 16V4m-5 5 5-5 5 5M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3"/>',
  activity: '<path d="M3 13h4l3-7 4 12 3-5h4"/>',
  sound: '<path d="M4 9v6h4l5 4V5L8 9zm13 0a4 4 0 0 1 0 6m2-9a8 8 0 0 1 0 12"/>',
  close: '<path d="m6 6 12 12M18 6 6 18"/>',
};

export const byId = id => document.getElementById(id);
export const icon = name => '<svg viewBox="0 0 24 24" aria-hidden="true">' + (paths[name] ?? "") + '</svg>';
export function hydrateIcons() {
  for (const node of document.querySelectorAll("[data-icon]")) node.innerHTML = icon(node.dataset.icon);
}
export function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, char => ({
    "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;",
  })[char]);
}
export const integer = value => new Intl.NumberFormat("ar-SA").format(value);
export const decimal = value => new Intl.NumberFormat("ar-SA", {maximumFractionDigits:1}).format(value);
export const confidence = value => new Intl.NumberFormat("ar-SA", {
  style:"percent", maximumFractionDigits:0,
}).format(value);
export const dateStamp = value => new Intl.DateTimeFormat("ar-SA", {
  calendar:"gregory", dateStyle:"short", timeStyle:"short",
}).format(new Date(value));
export const clock = () => new Intl.DateTimeFormat("ar-SA", {
  timeStyle:"short",
}).format(new Date());

export const labels = {
  fire:"حريق", smoke:"دخان", open:"بانتظار المراجعة", acknowledged:"قيد المعالجة", resolved:"مغلق",
  starting:"جارٍ الاتصال", running:"مراقبة نشطة", reconnecting:"يعيد الاتصال", stopping:"جارٍ الإيقاف",
  stopped:"متوقف", completed:"اكتمل التحليل", error:"تعذّر التشغيل", idle:"متوقفة", ready:"جاهز",
  rtsp:"كاميرا شبكة", webcam:"كاميرا الجهاز", video:"فيديو مرفوع",
};

export const errors = {
  blocked:"أوقف المتصفح تشغيل الصوت. حاول مرة أخرى.",
  model_error:"تعذّر تحميل نموذج الكشف المحلي. راجع مسار النموذج وإعدادات الجهاز.",
  source_unavailable:"تعذّر فتح المصدر أو قراءة الإطارات.",
  stream_disconnected:"انقطع الاتصال. يحاول راصد إعادة الاتصال تلقائياً.",
  processing_error:"تعذّرت معالجة الإطارات. أعد تشغيل المصدر.",
  cross_origin:"رُفض الطلب. استخدم لوحة راصد المحلية.",
  invalid_rtsp_address:"اكتب عنوان بث RTSP صالحاً بلا بيانات دخول أو معاملات في الرابط.",
  invalid_webcam_index:"أدخل رقم كاميرا من ٠ إلى ٢٠.",
  invalid_upload:"تعذّر قراءة الملف.",
  username_required:"أدخل اسم المستخدم عند إدخال كلمة مرور.",
  session_limit:"وصلت خدمة المراقبة إلى الحد الأقصى للجلسات النشطة.",
  already_active:"توجد جلسة نشطة لهذا المصدر.",
  camera_in_use:"أوقف مراقبة الكاميرا قبل تعديلها أو إزالتها.",
  unsupported_video:"صيغة الفيديو غير مدعومة.",
  upload_limit:"حجم الملف يتجاوز الحد الأقصى ٢٥٠ ميبيبايت.",
  empty_video:"ملف الفيديو فارغ.",
  invalid_request:"تحقّق من الحقول المطلوبة وحاول مجدداً.",
  unavailable:"لا يمكن الاتصال بخدمة راصد المحلية.",
  camera_missing:"الكاميرا غير موجودة.",
  incident_missing:"الإنذار غير موجود.",
  session_missing:"جلسة المراقبة غير موجودة.",
};

export function stateBadge(state) {
  return '<span class="state ' + esc(state) + '">' + esc(labels[state] ?? state) + '</span>';
}
export function severity(label) {
  return '<span class="severity ' + esc(label) + '">' + (labels[label] ?? "إنذار") + '</span>';
}
export async function api(path, {method="GET", data}={}) {
  const headers = {};
  let body = data;
  if (data && !(data instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(data);
  }
  let response;
  try { response = await fetch(path, {method, headers, body, cache:"no-store"}); }
  catch { throw new Error(errors.unavailable); }
  if (response.status === 204) return null;
  const result = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = result.detail;
    let key = typeof detail === "string" ? detail : "invalid_request";
    if (Array.isArray(detail)) {
      const match = detail.find(item => Object.keys(errors).some(code => (item.msg ?? "").includes(code)));
      if (match) key = Object.keys(errors).find(code => match.msg.includes(code));
    }
    throw new Error(errors[key] ?? errors.invalid_request);
  }
  return result;
}

let timer;
export function toast(message, error=false) {
  const target = byId("toast");
  target.textContent = message;
  target.classList.toggle("error", error);
  target.hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => { target.hidden = true; }, 4800);
}

export async function withSubmit(form, task, messageId) {
  const button = form.querySelector('button[type="submit"]');
  const output = messageId ? byId(messageId) : null;
  button.disabled = true;
  if (output) output.textContent = "";
  try { await task(); }
  catch (error) {
    if (output) output.textContent = error.message;
    else toast(error.message, true);
  } finally { button.disabled = false; }
}
