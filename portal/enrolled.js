(async function enrolled() {
  const origin = 'https://courses.aut.ac.ir';
  if (location.origin !== origin || document.body?.classList.contains('notloggedin') ||
      document.querySelector('form input[type=password]') || window.M?.cfg?.userid === 0) return null;
  const personal = /^\/my(?:\/|$)/.test(location.pathname);
  const region = '[data-region="courses-view"],.block_myoverview,#mycourses,.block_my_courses';
  const courses = new Map();
  function add(raw, title) {
    const id = String(raw || '');
    const name = String(title || '').replace(/\s+/g,' ').trim().slice(0,160);
    if (!/^[1-9]\d*$/.test(id) || id === '1' || !name || courses.has(id)) return false;
    courses.set(id, {external_id:id, name, url:origin+'/course/view.php?id='+id});
    return true;
  }
  // AUT renders the personal course list and calendar before the async cards.
  const overview = document.querySelector('[data-region="courses-view"][data-totalcoursecount]');
  const total = Number(overview?.dataset.totalcoursecount);
  function dashboard() {
    if (!personal) return;
    const block = document.querySelector('[data-block="course_list"],.block_course_list');
    for (const a of block?.querySelectorAll('a[href*="course/view.php"]') || []) {
      let u;
      try { u = new URL(a.href, location.href) } catch { continue }
      if (u.origin===origin && u.pathname==='/course/view.php')
        add(u.searchParams.get('id'), a.textContent.trim() || a.title);
    }
    const filter = document.querySelector('select.cal_courses_flt[name="course"],select[id^="calendar-course-filter-"]');
    for (const item of filter?.options || []) add(item.value,item.textContent);
    for (const card of overview?.querySelectorAll('[data-region="course-content"][data-course-id]') || []) {
      const title = card.querySelector('a.coursename .multiline[title]');
      if (title) add(card.dataset.courseId,title.title);
    }
  }
  dashboard();
  if (courses.size && courses.size===total && total<=100)
    return {courses:[...courses.values()],complete:true};
  const fromDashboard = new Map(courses);
  courses.clear();
  // Ask Moodle in the signed-in page, independent of dashboard filters.
  if (typeof window.require === 'function' && (personal || window.M?.cfg?.userid > 0)) {
    let timer;
    const timeout = new Promise((_,reject) => {timer = setTimeout(reject, 6500)});
    try {
      const ajax = await Promise.race([timeout,new Promise((resolve,reject) =>
        window.require(['core/ajax'],resolve,reject))]);
      let offset = 0, valid = true;
      for (let i=0; i<10 && courses.size<100; i++) {
        const [request] = ajax.call([{
          methodname:'core_course_get_enrolled_courses_by_timeline_classification',
          args:{classification:'all',limit:50,offset,sort:'fullname ASC'}
        }]);
        const page = await Promise.race([request,timeout]);
        if (!Array.isArray(page?.courses)) break;
        for (const c of page.courses) {
          if (!add(c?.id,c?.fullname || c?.shortname)) valid = false;
        }
        const next = Number(page.nextoffset ?? offset + page.courses.length);
        if (!page.courses.length || (page.courses.length < 50 && next-offset < 50)) {
          if (courses.size && valid && courses.size<=100 && (!total || total===courses.size) && [...fromDashboard.keys()].every(id=>courses.has(id))) return {courses:[...courses.values()],complete:true};
          break;
        }
        if (!Number.isSafeInteger(next) || next<=offset) break;
        offset = next;
      }
    } catch { /* Older installations may expose only the HTML overview. */ }
    finally { clearTimeout(timer) }
  }
  for (const course of fromDashboard.values()) add(course.external_id,course.name);
  // Cards may be hydrated after DOMContentLoaded. A visible subset is never authoritative.
  const cards = '[data-course-id],.coursebox[data-courseid],.course-card[data-courseid]';
  for (let i=0; i<20; i++) {
    dashboard();
    for (const el of document.querySelectorAll('a[href*="course/view.php"],'+cards)) {
      if (!personal && !el.closest(region)) continue;
      const link = el.matches('a[href]') ? el : el.querySelector('a[href*="course/view.php"]');
      let id = el.dataset.courseId || el.dataset.courseid;
      if (link) {
        let u;
        try { u = new URL(link.href,location.href) } catch { continue }
        if (u.origin!==origin || u.pathname!=='/course/view.php') continue;
        id = u.searchParams.get('id') || id;
      }
      const label = el.querySelector('.multiline[title],.coursename [aria-hidden=true],.multiline,.coursename,.course-title,h3');
      add(id, label?.title || label?.innerText || label?.textContent || link?.title ||
        link?.innerText || link?.getAttribute('aria-label') || el.dataset.courseName);
    }
    if ((courses.size && (!total || courses.size>=total)) || (!personal && !document.querySelector(region))) break;
    await new Promise(resolve=>setTimeout(resolve,300));
  }
  return {courses:[...courses.values()].slice(0,100),complete:false};
})
