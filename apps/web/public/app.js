let icons = {
  star: "M12 1C13.4 8.6 15.4 10.6 23 12 15.4 13.4 13.4 15.4 12 23 10.6 15.4 8.6 13.4 1 12 8.6 10.6 10.6 8.6 12 1Z M4 4L7 7M17 17L20 20M4 20L7 17M17 7L20 4",
  clock: "M22 12a10 10 0 1 0-20 0 10 10 0 1 0 20 0M12 6v6l4 2",
  user: "M16 7a4 4 0 1 0-8 0 4 4 0 1 0 8 0 M4 21a8 7 0 0 1 16 0",
  scissors:
    "M8 6a3 3 0 1 0-6 0 3 3 0 1 0 6 0M8 18a3 3 0 1 0-6 0 3 3 0 1 0 6 0M8 8l13 12M8 16L21 4",
  grid: "M3 3h7v7H3zM14 3h7v7h-7zM14 14h7v7h-7zM3 14h7v7H3z",
  left: "M15 5l-7 7 7 7",
  back: "M10 6l6 6-6 6",
  exit: "M10 4H4v16h6M10 12h12l-5-5M22 12l-5 5",
  check: "M5 12l5 5L20 6",
  cal: "M3 6q0-1 1-1h16q1 0 1 1v14H3ZM7 3v4m10-4v4M3 10h18M8 15h.5m4 0h.5m4 0h.5",
  bell: "M18 10a6 6 0 0 0-12 0l-2 7h16zM10 20q2 3 4 0M12 4V2",
  lock: "M5 10h14v11H5zM8 10V7a4 4 0 1 1 8 0v3M12 14v3",
  swap: "M3 7h17l-4-4M21 17H4l4 4",
  list: "M9 5h12M9 12h12M9 19h12M3 5h1M3 12h1M3 19h1",
  mail: "M2 5h20v14H2zM2 5l10 8L22 5",
  plus: "M4 12h16M12 4v16",
  refresh: "M20 5v6h-6M20 11a8 8 0 1 0-1 6",
};
const icon = (k, s = 20) =>
  `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[k]}"/></svg>`;
const brand = `<div class="brand">${icon("star", 36)}ستاره‌یک</div>`;
const el = (s) => document.querySelector(s),
  root = el("#app"),
  modal = el("dialog"),
  notice = el("#toast"),
  esc = (s) =>
    String(s ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
// The filming adapter is opt-in. The standard site authenticates with FastAPI.
const studio = document.documentElement.hasAttribute("data-studio");
function localDay() {
  const date = new Intl.DateTimeFormat("sv-SE", {
    timeZone: "Asia/Tehran",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  });
  return date.format(new Date());
}
function plusDay(d, offset) {
  const t = new Date(d + "T00:00:00Z");
  t.setUTCDate(t.getUTCDate() + offset);
  return t.toISOString().slice(0, 10);
}
const today = studio ? "2026-12-23" : localDay();
const days = studio
  ? [3, 6, 7, 10, 13, 14].map((n) => plusDay(today, n))
  : Array.from({ length: 90 }, (_, n) => plusDay(today, n));
const fmt = (d, f) =>
    new Date(d).toLocaleDateString("fa-IR", { timeZone: "Asia/Tehran", ...f }),
  day = (d) => fmt(d, { day: "numeric", month: "long" }),
  wd = (d) => fmt(d, { weekday: "long" }),
  date = (d) => wd(d) + " " + day(d),
  tm = (d) =>
    new Date(d).toLocaleTimeString("en-GB", {
      timeZone: "Asia/Tehran",
      hour: "2-digit",
      minute: "2-digit",
    });
let me,
  auth,
  view,
  selected,
  dd = 0,
  allSlots,
  act,
  timeout,
  filter = "all",
  bd = today,
  ad = 0,
  range = 0;
let profiles = [
  ["sina", "سینا نوری", "مشتری", "user"],
  ["mahan", "ماهان نیک‌پی", "آرایشگر", "scissors"],
  ["niloofar", "نیلوفر صدری", "مدیر سالن", "grid"],
  ["amir", "امیر کیانی", "مشتری", "user"],
];
const navs = {
  customer: { book: "گرفتن نوبت", mine: "نوبت‌های من" },
  barber: { barber: "برنامهٔ روزانه" },
  admin: {
    admin: "نمای کلی",
    manage: "نوبت‌ها",
    schedule: "برنامهٔ کاری",
    logs: "رویدادها",
    ...(studio ? { mail: "پیام‌ها" } : {}),
  },
};
const stats = {
  done: "انجام‌شده",
  reserved: "رزروشده",
  cancelled: "لغوشده",
  no_show: "غیبت",
  pending: "در صف",
  sent: "ارسال‌شده",
  failed: "متوقف",
};
const stat = (s) => `<span class="tag ${esc(s)}">${stats[s] || esc(s)}</span>`;
const btn = (label, action, c = "primary", id = "", a = "") =>
  `<button class="${c}" data-id="${id}" onclick="${action}" ${a}>${label}</button>`;
const tag = (s, c = "") => `<span class="tag ${c}">${s}</span>`;
const lead = (s, h, extra = "") =>
  `<div class="lead"><div><h1>${s}</h1><p class="sub">${h}</p></div>${extra}</div>`;
const line = (a, b) => `<div class="line"><div>${a}</div>${b}</div>`;
const times = (b) => `<bdi>${b.start_at_local} – ${b.end_at_local}</bdi>`;
const opts = (l, value, label = date) =>
  l
    .map(
      (d) =>
        `<option value="${d}" ${d == value ? "selected" : ""}>${label(d)}</option>`,
    )
    .join("");
let busy = 0;
function toast(s) {
  notice.innerText = s;
  notice.style.display = "block";
  clearTimeout(timeout);
  timeout = setTimeout(() => (notice.style.display = "none"), 2300);
}
window.addEventListener("unhandledrejection", (e) => {
  console.error(e.reason.message);
  toast(e.reason.message);
});
async function api(path, method = "GET", data) {
  let r = await fetch(path.startsWith("/") ? path : "/api/v1/" + path, {
    method,
    headers: {
      ...(studio ? { "X-Studio": "1" } : {}),
      ...(auth ? { Authorization: "Bearer " + auth } : {}),
      ...(data ? { "Content-Type": "application/json" } : {}),
    },
    body: data ? JSON.stringify(data) : undefined,
  });
  if (r.status === 204) return null;
  if (r.status === 401 && auth) {
    home();
    throw Error("لطفاً دوباره وارد شوید.");
  }
  let v = await r.json().catch(() => ({}));
  if (!r.ok)
    throw Error(
      typeof v.detail == "string" && /[آ-ی]/.test(v.detail)
        ? v.detail
        : "درخواست انجام نشد. دوباره تلاش کنید.",
    );
  return v;
}
function home() {
  busy++;
  me = null;
  auth = null;
  modal.close();
  appointments = [];
  users = [];
  allSlots = [];
  act = null;
  if (!studio) {
    root.innerHTML = `<div class="landing"><article>${brand}<h1>آرایشگاه ستاره‌یک</h1><p>برای مشاهدهٔ برنامه و نوبت‌ها وارد حساب خود شوید.</p>
    <form class="signin"><label>نام کاربری<input dir="auto" name="username" required autocomplete="username"></label>
    <label>رمز عبور<input type="password" dir="ltr" name="password" autocomplete="current-password" required></label>
    <button class="primary wide" type="submit">ورود به حساب ${icon("left")}</button>
    <p role="alert"></p></form><div class="eyebrow" style="text-align:right">SETAREYEK &nbsp; / &nbsp; BARBER STUDIO</div></article><aside></aside></div>`;
    el(".signin").addEventListener("submit", async (e) => {
      e.preventDefault();
      const form = e.currentTarget,
        button = form.querySelector("button");
      button.disabled = true;
      try {
        await enter(Object.fromEntries(new FormData(form)));
      } catch (err) {
        auth = null;
        me = null;
        form.querySelector("[role=alert]").textContent = err.message;
      } finally {
        button.disabled = false;
      }
    });
    return;
  }
  root.innerHTML = `<div class="landing"><article>${brand}<h1>آرایشگاه ستاره‌یک</h1><p>برای ورود، حساب خود را انتخاب کنید.</p><div class="profiles">${profiles.map(([key, n, r, i]) => btn(`<div class="row"><i>${icon(i, 23)}</i><div><strong>${n}</strong><small>${r}</small></div></div>${icon("left")}`, `enter('${key}')`, "between", key)).join("")}</div><div class="eyebrow" style="text-align:right">SETAREYEK &nbsp; / &nbsp; BARBER STUDIO</div></article><aside></aside></div>`;
}
async function enter(k) {
  const r = studio
    ? await api("/demo/" + k, "POST")
    : await api("auth/login", "POST", k);
  me = r.user;
  auth = r.access_token;
  dd = ad = range = 0;
  selected = null;
  bd = today;
  filter = "all";
  if (!studio && me.role !== "barber") {
    // Start on the next service day, but keep the earlier calendar dates accessible.
    const response = await api("slots").catch(() => null);
    ad = Math.max(0, days.indexOf(response?.date_local));
    range = Math.floor(ad / 3) * 3;
    dd = ad - range;
  }
  await go(Object.keys(navs[me.role])[0]);
}
async function go(k = view, top = true) {
  if (!me || !Object.hasOwn(navs[me.role], k)) return;
  modal.close();
  let v = ++busy;
  view = k;
  selected = null;
  let html = await { book, mine, barber, admin, manage, schedule, logs, mail }[
    k
  ]();
  if (v !== busy) return;
  root.innerHTML = `<header><div class="wrap between">${brand}<nav>${Object.entries(
    navs[me.role],
  )
    .map(([a, b]) => btn(b, `go('${a}')`, "tab " + (view === a ? "on" : ""), a))
    .join(
      "",
    )}</nav>${btn(esc(me.full_name) + icon("exit", 17), "home()", "exit", "exit")}</div></header><div class="wrap"><main>${html}</main></div>`;
  if (top) scrollTo(0, 0);
}
function popup(inner, action, title, back = "بازگشت", kind = "primary") {
  act = action;
  modal.innerHTML =
    inner +
    `<div class="row controls">${btn(title, "execute(this)", kind, "accept")}${back ? btn(back, "modal.close()", "ghost", "back") : ""}</div>`;
  if (!modal.open) modal.showModal();
}
async function execute(b) {
  b.disabled = true;
  try {
    await act();
  } catch (e) {
    modal.close();
    throw e;
  } finally {
    b.disabled = false;
  }
}
function success(s, m, action, label) {
  popup(
    `<div class="center"><div class="round symbol">${icon("check", 38)}</div><h1>${s}</h1><p>${m}</p></div>`,
    action,
    label,
    "",
  );
}
async function book() {
  allSlots = await Promise.all(
    days.slice(range, range + 3).map((d) => api("slots?date=" + d)),
  );
  if (!studio) {
    for (const day of allSlots) {
      for (const slot of day.slots)
        if (Date.parse(slot.start_at_utc) <= Date.now()) slot.available = false;
      day.available = day.slots.filter((q) => q.available).length;
    }
  }
  let s = allSlots[dd],
    mine = s.user_has_reserved_booking || s.user_has_completed_booking,
    wait = s.user_can_join_waitlist;
  const pages = studio
    ? btn(
        range ? "هفتهٔ قبل " + icon("back", 15) : "هفتهٔ بعد " + icon("left", 15),
        "range=range?0:3;dd=0;go()",
        "sub",
        "week",
      )
    : `<div class="row">${btn(icon("back", 16) + " قبلی", "range-=3;dd=0;go()", "sub", "prev", range === 0 ? "disabled" : "")}${btn("بعدی " + icon("left", 16), "range+=3;dd=0;go()", "sub", "next", range + 3 >= days.length ? "disabled" : "")}</div>`;
  return `<section class="booking"><div class="stack"><div class="hero"><small>آرایشگاه ستاره‌یک</small><h1>سلام ${esc(me.first_name)}،</h1><p>برای چه روزی وقت می‌خوای؟</p></div>
 <div class="box"><div class="between"><h2>روز مراجعه</h2>${pages}</div>
 <div class="daygrid">${allSlots.map((q, i) => btn(`<span>${wd(q.date_local)}</span><b>${day(q.date_local)}</b><small class="${q.available ? "" : "full"}">${q.available ? q.available + " وقت آزاد" : q.fully_booked ? "تکمیل" : "بسته"}</small>`, `dd=${i};go()`, "day " + (dd === i ? "on" : ""), "day" + i)).join("")}</div></div></div>
 <div class="box"><div class="between"><h2>ساعت مراجعه</h2>${tag(icon("clock", 16) + "۳۰ دقیقه", "info")}</div>
 ${s.schedule_source == "override" && s.schedule_reason ? `<div class="note">${esc(s.schedule_reason)} · ${s.total} نوبت</div>` : ""}
 <div class="slots">${s.slots.map((q, i) => btn(q.start_at_local, `choose(${i},this)`, "", "s" + i, !q.available || mine ? "disabled" : "")).join("")}</div>
 ${mine ? btn("مشاهدهٔ نوبت من", `go('mine')`, "soft wide", "openmine") : s.user_is_waitlisted && s.fully_booked ? `<div class="note">${icon("bell")} در فهرست انتظار این روز هستید.</div>` : wait ? btn(icon("bell") + " عضویت در فهرست انتظار", "waiting()", "primary wide", "wait") : !s.available ? '<div class="note">این روز برای رزرو بسته است.</div>' : btn("انتخاب ساعت", "review()", "primary wide", "continue", "disabled")}
 <p class="slottext" style="margin-top:10px">${s.fully_booked ? "ظرفیت این روز تکمیل شده است." : "ساعت‌ها به وقت تهران است."}</p></div></section>`;
}
function choose(i, b) {
  selected = allSlots[dd].slots[i];
  document
    .querySelectorAll(".slots button")
    .forEach((e) => e.classList.toggle("on", e === b));
  let c = el("[data-id=continue]");
  c.disabled = false;
  c.innerHTML = "ادامه و بررسی نوبت" + icon("left", 17);
}
function review() {
  if (!selected) return;
  let d = allSlots[dd].date_local,
    q = selected;
  popup(
    `<div class="between"><h1>تأیید نوبت</h1>${icon("cal", 26)}</div>${line("مراجعه‌کننده", esc(me.full_name))}${line("روز مراجعه", date(d))}${line("ساعت", times(q))}<div class="note">لغو نوبت زمانی ممکن است که بیش از یک ساعت تا شروع آن مانده باشد.</div>`,
    async () => {
      let b = await api("bookings", "POST", { slot_start_at: q.start_at_utc });
      success(
        "نوبت ثبت شد",
        `${date(d)}، ساعت ${q.start_at_local}<br><small>شمارهٔ نوبت ${b.id}</small>`,
        () => go("mine"),
        "مشاهدهٔ نوبت‌های من",
      );
    },
    "تأیید و رزرو",
  );
}
function waiting() {
  let q = allSlots[dd];
  popup(
    `<div class="round">${icon("bell")}</div><h1>فهرست انتظار</h1><p>اگر نوبتی در روز ${date(q.date_local)} آزاد شود، به این نشانی ایمیل می‌فرستیم.</p>${line("ایمیل", esc(me.email))}<p class="note">عضویت در فهرست، رزرو قطعی نیست.</p>`,
    async () => {
      await api("waitlist", "POST", { slot_start_at: q.slots[0].start_at_utc });
      success(
        "عضویت ثبت شد",
        "در فهرست انتظار " + date(q.date_local) + " هستید.",
        () => go(),
        "متوجه شدم",
      );
    },
    "عضویت",
  );
}
async function mine() {
  let items = await api("bookings/me"),
    up = items.filter((x) => x.status == "reserved"),
    prev = items.filter((x) => x.status != "reserved").reverse();
  return (
    lead("نوبت‌های من", esc(me.full_name) + "  ·  آرایشگاه ستاره‌یک") +
    `<div class="grid"><section class="stack">${up.map((b) => `<div class="ticket"><p>نوبت پیش رو</p><h1>${date(b.start_at)}</h1><div class="bigtime">${times(b)}</div><div class="divider"></div><div class="between"><small>شمارهٔ نوبت ${b.id}</small>${btn("لغو نوبت", `cancel(${b.id},'${b.start_at}')`, "ghost tiny", "cancel")}</div></div>`).join("") || `<div class="hero tools"><h2>نوبت فعالی ندارید</h2><p>یک ساعت آزاد انتخاب کنید.</p></div>`}${btn("گرفتن نوبت جدید", `go('book')`, "primary wide", "new")}</section><section class="box"><h2>سابقهٔ مراجعه</h2>${prev.map((b) => line(`<b>${date(b.start_at)}</b><small>${times(b)}</small>`, stat(b.status))).join("") || '<p class="sub">هنوز مراجعه‌ای ثبت نشده است.</p>'}</section></div>`
  );
}
function cancel(id, d) {
  popup(
    `<h1>لغو نوبت</h1><p>نوبت ${date(d)}، ساعت ${tm(d)} لغو شود؟</p><p class="note">با لغو، این زمان در اختیار دیگران قرار می‌گیرد.</p>`,
    async () => {
      await api("bookings/" + id, "DELETE");
      await go("mine");
      toast("نوبت لغو شد");
    },
    "تأیید لغو",
    "بازگشت",
    "negative",
  );
}

let appointments = [],
  locks = [],
  templates = [],
  users = [],
  exception = [];
const statsRow = (list) =>
  `<div class="stats">${list.map(([name, value], i) => `<div class="box ${i == 0 ? "dark" : ""}"><small>${name}</small><b>${value}</b></div>`).join("")}</div>`;
const query = (d) => "from_date=" + d + "&to_date=" + d,
  sorted = (list) =>
    list.sort((a, b) => a.start_at_local.localeCompare(b.start_at_local));
const person = (n) =>
  `<div class="row"><i class="round">${esc(n[0])}</i><b>${esc(n)}</b></div>`;
const fullname = (b) =>
  b.user_name || b.user_first_name + " " + b.user_last_name;
function timeline(list, kind) {
  return `<div class="timeline">${list.map((b) => `<div class="line"><bdi class="time">${b.start_at_local}</bdi>${person(fullname(b))}<div>${stat(b.status)}</div><div class="row">${b.status != "reserved" ? "" : kind == "barber" ? btn(icon("check", 16) + " انجام شد", `mark(${b.id},'done')`, "soft tiny", "done" + b.id) + btn("غیبت", `mark(${b.id},'no_show')`, "negative tiny", "skip" + b.id) : btn(icon("swap", 16) + " انتقال نوبت", `transfer(${b.id})`, "soft tiny", "move" + b.id)}</div></div>`).join("") || '<div class="note">نوبتی در این بخش ثبت نشده</div>'}</div>`;
}
const tabs = () =>
  `<div class="row tabs">${["all", "reserved", "done", "no_show", "cancelled"].map((k) => btn(stats[k] || "همه", `filter='${k}';go(view,false)`, filter === k ? "on" : "", "f" + k)).join("")}</div>`;
async function barber() {
  appointments = await api("barber/bookings?" + query(bd));
  const count = (k) => appointments.filter((x) => x.status == k).length;
  return (
    lead(
      "برنامهٔ روزانه",
      esc(me.full_name) + "  ·  آرایشگر",
      `<select class="picker" onchange="bd=this.value;filter='all';go()">${opts(studio ? [today, ...days] : days, bd)}</select>`,
    ) +
    statsRow([
      ["کل نوبت‌ها", appointments.length],
      ["رزروشده", count("reserved")],
      ["انجام‌شده", count("done")],
      ["غیبت", count("no_show")],
    ]) +
    `<div class="box"><div class="between"><h2>مراجعه‌کنندگان</h2>${tabs()}</div>${timeline(
      appointments.filter((b) => filter == "all" || b.status == filter),
      "barber",
    )}</div>`
  );
}
async function mark(id, state) {
  const b = appointments.find((x) => x.id == id);
  popup(
    `<h1>${state == "done" ? "پایان کار" : "ثبت غیبت"}</h1>${line("مراجعه‌کننده", esc(b.user_name))}${line("ساعت مراجعه", times(b))}`,
    async () => {
      await api("barber/bookings/" + id + ":" + state, "POST");
      await go("barber", false);
    },
    state == "done" ? "انجام شد" : "تأیید غیبت",
  );
}
async function admin() {
  let [s, t, b] = await Promise.all([
    api("slots?date=" + days[ad]),
    api("admin/bookings?per_page=100&" + query(today)),
    api(
      "admin/bookings?from_date=" +
        plusDay(today, -6) +
        "&to_date=" +
        today +
        "&per_page=100&status=no_show",
    ),
  ]);
  let n = s.slots.filter((q) => q.reason == "booked").length;
  return (
    lead(
      "نمای کلی سالن",
      esc(me.full_name) + "  ·  مدیریت آرایشگاه",
      tag(icon("cal", 17) + " امروز، " + date(today), "info"),
    ) +
    statsRow([
      ["نوبت‌های امروز", t.total],
      ["انجام‌شده", t.bookings.filter((i) => i.status == "done").length],
      ["غیبت در ۷ روز", b.total],
      ["ظرفیت آزاد", s.available],
    ]) +
    `<div class="grid"><div class="box"><div class="between"><h2>تقویم ظرفیت</h2><select class="picker" onchange="ad=days.indexOf(this.value);go()">${opts(days, days[ad])}</select></div>
 <div class="slots">${s.slots.map((q) => btn(q.start_at_local, `go('manage')`, "", "", "" + (q.available ? "" : "disabled"))).join("")}</div>
 <div class="between"><small>${s.available} وقت آزاد از ${s.total} نوبت</small>${btn("مدیریت نوبت‌ها " + icon("left", 16), `filter='all';go('manage')`, "soft tiny", "bookinglist")}</div></div>
 <div class="stack"><div class="hero side br"><p>${date(days[ad])}</p><h1>${n} نوبت از ${s.total} نوبت</h1><div class="meter"><i style="width:${(n * 100) / (s.total || 1)}%"></i></div><small>${s.total ? Math.round((n * 100) / s.total) + "٪ ظرفیت رزرو شده" : "تعطیل"}</small></div>
 <div class="box between"><div class="row"><div class="round pale">${icon("cal")}</div><div><h3>تقویم کاری سالن</h3><small>ساعت کاری و تغییرات موردی</small></div></div>${btn(icon("left", 20), `go('schedule')`, "ghost tiny", "cal")}</div></div></div>`
  );
}
async function listCustomers() {
  let result = await api("users?per_page=100");
  for (let page = 2; page <= result.total_pages; page++) {
    const batch = await api("users?per_page=100&page=" + page);
    result.users.push(...batch.users);
  }
  return result;
}
async function manage() {
  let [b, p] = await Promise.all([
    api("admin/bookings?per_page=100&" + query(days[ad])),
    listCustomers(),
  ]);
  appointments = sorted(b.bookings);
  users = p.users.filter((u) => u.is_active && u.role == "customer");
  return (
    lead(
      "مدیریت نوبت‌ها",
      "فهرست رزروها و انتقال بین مشتریان",
      `<select class="picker" onchange="ad=days.indexOf(this.value);filter='all';go()">${opts(days, days[ad])}</select>`,
    ) +
    `<div class="box"><div class="between"><h2>${b.total} نوبت</h2>${tabs()}</div>${timeline(
      appointments.filter((x) => filter == "all" || x.status == filter),
      "admin",
    )}</div>`
  );
}
function transfer(id) {
  let b = appointments.find((x) => x.id == id),
    alt = users
      .filter(
        (u) =>
          !appointments.some(
            (x) =>
              x.user_id === u.id && ["reserved", "done"].includes(x.status),
          ),
      )
      .sort((a, b) => a.id - b.id);
  if (!alt.length) return toast("مشتری دیگری برای انتقال وجود ندارد");
  popup(
    `<h1>انتقال نوبت</h1>${line("مشتری فعلی", esc(fullname(b)))}${line(date(b.date_local), times(b))}<br>مشتری جدید<select id="target">${alt.map((u) => `<option value="${u.id}">${esc(u.first_name + " " + u.last_name)}</option>`).join("")}</select>دلیل انتقال<input id="reason" placeholder="دلیل را وارد کنید">`,
    async () => {
      const reason = el("#reason").value.trim();
      if (!reason) {
        el("#reason").focus();
        return;
      }
      await api("admin/bookings/" + id + ":transfer", "POST", {
        new_user_id: +el("#target").value,
        reason,
      });
      await go();
      toast("نوبت منتقل شد");
    },
    "تأیید انتقال",
  );
}
const week = [
  "دوشنبه",
  "سه‌شنبه",
  "چهارشنبه",
  "پنجشنبه",
  "جمعه",
  "شنبه",
  "یکشنبه",
];
const periods = (t) =>
  t.intervals
    ?.map((x) => `<bdi>${x.start} – ${x.end}</bdi>`)
    .join(" &nbsp; / &nbsp; ") || "تعطیل";
async function schedule() {
  [templates, exception, locks] = await Promise.all([
    api("admin/schedule/templates"),
    api("admin/schedule/overrides"),
    api("admin/day-locks"),
  ]);
  return (
    lead(
      "برنامهٔ کاری سالن",
      "ساعت محلی تهران  ·  هر نوبت ۳۰ دقیقه",
      btn(icon("plus") + " تغییر یک روز", "editDay()", "primary", "addday"),
    ) +
    `<div class="grid"><section class="stack"><div class="box"><h2>الگوی هفتگی</h2>${(studio
      ? [5, 1, 2]
      : [5, 6, 0, 1, 2, 3, 4]
    )
      .map(
        (w) =>
          templates.find((q) => q.weekday == w) || {
            weekday: w,
            is_active: false,
            intervals: [],
          },
      )
      .map((t) =>
        line(
          `<div class="row">${icon("cal", 19)} <b>${week[t.weekday]}</b></div><p class="sub" style="margin-right:31px;font-size:16px">${t.is_active ? periods(t) : "غیرفعال"}</p>`,
          btn(
            "ویرایش",
            `editWeek(${t.weekday})`,
            "soft tiny",
            "edit" + t.weekday,
          ),
        ),
      )
      .join(
        "",
      )}</div><div class="box between"><div class="row"><div class="round pale">${icon("lock")}</div><div><h3>تعطیلی اضطراری</h3><small>بستن روز و لغو نوبت‌های فعال</small></div></div>${btn("قفل روز", "lockDay()", "negative tiny", "lock")}</div></section><section class="stack"><div class="hero tools"><small>تقویم آرایشگاه</small><h1>${fmt(today, { month: "long", year: "numeric" })}</h1><p>${templates.filter((t) => t.is_active).length} روز کاری در هفته</p></div><div class="box"><h2>تغییرات موردی</h2>${exception.map((t) => line(`<b>${date(t.date)}</b><small>${esc(t.reason)} · ${periods(t)}</small>`, btn("جزئیات", `editDay(${t.id})`, "soft tiny", "override"))).join("")}${locks.map((l) => line(`<b>${date(l.day)}</b><small>${esc(l.reason)}</small>`, btn("باز کردن", `unlock(${l.id})`, "negative tiny", "unlock"))).join("")}${!exception.length && !locks.length ? '<p class="sub">تغییری ثبت نشده است.</p>' : ""}</div></section></div>`
  );
}
function periodControls(t, i) {
  return `<div class="calendar">${["start", "end"].map((a, j) => `<label class="sub">${j ? "پایان" : "شروع"}<input type="time" step="1800" value="${t?.[a] || ""}" id="${a + i}"></label>`).join("")}</div>`;
}
function period(i) {
  return { start: el("#start" + i).value, end: el("#end" + i).value };
}
function editWeek(w) {
  let t = templates.find((x) => x.weekday === w) || { intervals: [] };
  popup(
    `<h1>برنامهٔ ${week[w]}‌ها</h1><p class="note">مدت هر نوبت ۳۰ دقیقه است.</p>بازهٔ صبح${periodControls(t.intervals[0], 0)}بازهٔ بعدازظهر${periodControls(t.intervals[1], 1)}`,
    async () => {
      await api("admin/schedule/templates/" + w, "PUT", {
        intervals: [period(0), period(1)]
          .filter((p) => p.start && p.end)
          .concat(t.intervals.slice(2)),
        slot_minutes: t.slot_minutes || 30,
        is_active: true,
      });
      await go();
    },
    "ذخیرهٔ تغییرات",
  );
}
function editDay(id) {
  let t = exception.find((q) => q.id == id) || {
    date: days[4],
    intervals: [{ start: "09:00", end: "13:00" }],
  };
  popup(
    `<h1>برنامهٔ یک روز</h1><select id="special">${opts(days.includes(t.date) ? days : [t.date, ...days], t.date)}</select>بازهٔ کاری${periodControls(t.intervals?.[0], 0)}دلیل تغییر<input id="reason" value="${esc(t.reason)}"><small>این تغییر فقط برای تاریخ انتخاب‌شده اعمال می‌شود.</small>`,
    async () => {
      await api("admin/schedule/overrides", "POST", {
        date: el("#special").value,
        slot_minutes: t.slot_minutes || 30,
        intervals: [period(0), ...(t.intervals || []).slice(1)],
        reason: el("#reason").value,
      });
      await go();
    },
    "ثبت برنامه",
  );
}
async function lockDay() {
  const d = days.findLast((x) => !locks.some((l) => l.day == x));
  if (!d) return toast("همهٔ روزها قفل شده‌اند");
  let target =
    studio && !locks.some((l) => l.day === days[3])
      ? days[3]
      : days.find((x) => !locks.some((l) => l.day === x));
  popup(
    `<h1>قفل روز کاری</h1><select id="lockdate">${opts(
      days.filter((x) => !locks.some((l) => l.day == x)),
      target,
    )}</select>دلیل تعطیلی<input id="reason" placeholder="دلیل را وارد کنید"><p class="note">همهٔ نوبت‌های فعال این روز لغو می‌شوند. باز کردن قفل، نوبت‌ها را برنمی‌گرداند.</p>`,
    async () => {
      let reason = el("#reason").value.trim();
      if (!reason) return el("#reason").focus();
      let d = el("#lockdate").value,
        r = await api("admin/day-locks", "POST", { day: d, reason });
      success(
        "روز قفل شد",
        date(d) + " · " + r.cancelled_count + " نوبت لغو شد",
        () => go(),
        "مشاهدهٔ برنامه",
      );
    },
    "قفل و لغو نوبت‌ها",
    "بازگشت",
    "negative",
  );
}
function unlock(id) {
  popup(
    "<h1>باز کردن قفل روز</h1><p>امکان گرفتن نوبت در این روز فعال شود؟</p>",
    async () => {
      await api("admin/day-locks/" + id, "DELETE");
      await go();
    },
    "باز کردن",
  );
}
const labels = {
  transfer_booking: "انتقال نوبت",
  mark_done: "پایان کار",
  mark_no_show: "ثبت غیبت",
  no_show: "ثبت غیبت",
  create_booking: "ثبت نوبت",
  cancel_by_user: "لغو توسط مشتری",
  join_waitlist: "عضویت در فهرست انتظار",
  day_lock_create: "قفل روز",
  day_lock_remove: "باز کردن قفل",
  waitlist_notify_dispatch_queued: "اطلاع به فهرست انتظار",
  login_success: "ورود به حساب",
  cancel_by_admin: "لغو توسط مدیر",
};
async function logs() {
  let { logs } = await api("admin/audit-logs?per_page=60");
  return (
    lead(
      "گزارش رویدادها",
      "ردیابی عملیات سالن بر اساس مسئول و شمارهٔ نوبت",
      tag(icon("list") + " سوابق عملیات", "info"),
    ) +
    `<div class="box">${logs
      .filter((l) => l.action != "login_success")
      .slice(0, 20)
      .map(
        (l) =>
          `<div class="line events"><b>${labels[l.action] || esc(l.action)}</b><span>${esc(l.actor_name || "سامانه")}</span><span class="sub">${esc(l.meta?.reason) || "—"}</span><div>${l.booking_id ? tag("نوبت " + l.booking_id, "info") : ""}</div></div>`,
      )
      .join("")}</div>`
  );
}
const msgs = {
  admin_day_lock_cancel: "تعطیلی سالن",
  booking_reminder: "یادآوری نوبت",
  booking_confirm: "تأیید رزرو",
  booking_cancel: "لغو نوبت",
  waitlist_notify: "آزاد شدن نوبت",
  transfer_new_user: "انتقال به مشتری جدید",
  transfer_old_user: "انتقال از مشتری قبلی",
  day_lock: "تعطیلی سالن",
};
async function mail() {
  let q = await api("/demo/queue");
  return (
    lead(
      "صف پیام‌ها",
      "پیگیری تأیید، یادآوری و تغییرات نوبت‌ها",
      tag(icon("mail") + " ایمیل", "info"),
    ) +
    `<div class="box">${q.map((x) => `<div class="line events"><b>${msgs[x.kind] || esc(x.kind)}</b><bdi>${esc(x.to)}</bdi><span>${day(x.at)}، ${tm(x.at)}</span><div>${stat(x.status)}</div></div>`).join("") || '<p class="sub">پیامی در صف نیست.</p>'}</div>`
  );
}
home();
