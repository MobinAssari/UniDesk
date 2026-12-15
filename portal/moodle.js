(async function extractCurrentPage() {
  const host = location.hostname.toLowerCase();
  const pageUrl = location.href;
  const pageTitle = document.title || '';
  const capturedAt = new Date().toISOString();
  const result = {
    platform: 'unsupported', page_url: pageUrl, page_title: pageTitle, captured_at: capturedAt,
    courses: [], tasks: [], resources: [], preview_text: ''
  };

  const clean = (value, max = 5000) => String(value || '').replace(/\u00a0/g, ' ').replace(/[ \t]+/g, ' ').replace(/\n{3,}/g, '\n\n').trim().slice(0, max);
  const getId = (url, key = 'id') => { try { return new URL(url, location.origin).searchParams.get(key) || ''; } catch { return ''; } };
  const onlyLocalMoodleUrl = (url) => { try { const u = new URL(url, location.origin); return u.origin === location.origin && u.hostname === 'courses.aut.ac.ir'; } catch { return false; } };
  const courseIdFromBody = (doc = document) => {
    const cls = doc.body?.className || '';
    const match = String(cls).match(/(?:^|\s)course-(\d+)(?:\s|$)/);
    return match?.[1] || '';
  };
  const textWithoutNoise = (el) => {
    if (!el) return '';
    const clone = el.cloneNode(true);
    clone.querySelectorAll('script,style,noscript,button,input,textarea,select,.accesshide,.visually-hidden,.sr-only').forEach(x => x.remove());
    return clean(clone.innerText || clone.textContent || '');
  };
  const labelValue = (el) => {
    const raw = clean(el?.innerText || el?.textContent || '', 500);
    return raw.replace(/^(?:مهلت|موعد|زمان تحویل|آخرین مهلت|due date|opened|باز شده)\s*[:：]?\s*/i, '').trim();
  };
  const parseAssignmentDoc = (doc, url, courseExternalId, courseName) => {
    const title = clean(doc.querySelector('#page-header h1, .page-header-headings h1, h1')?.innerText || doc.title || 'تمرین دانشگاه', 240);
    const dateEls = [...doc.querySelectorAll('[data-region="activity-dates"] .date-item')];
    const dueEl = dateEls.find(el => /مهلت|موعد|زمان تحویل|آخرین مهلت|due date/i.test(el.innerText || el.textContent || ''));
    const dueLabel = dueEl ? labelValue(dueEl) : '';
    const intro = doc.querySelector('#intro, .activity-description');
    const desc = textWithoutNoise(intro).slice(0, 5000);
    const id = getId(url);
    const attachmentRoots = [...new Set([
      ...doc.querySelectorAll('#intro, .activity-description, [data-region="activity-information"] .activity-details')
    ])];
    const attachmentNodes = attachmentRoots.flatMap(root => [
      ...root.querySelectorAll('a[href*="/pluginfile.php"], img[src*="/pluginfile.php"]')
    ]);
    const files = [...new Map(attachmentNodes.map(el => {
      const fileUrl = el.href || el.src || '';
      let derivedName = '';
      try { derivedName = decodeURIComponent(new URL(fileUrl).pathname.split('/').filter(Boolean).pop() || ''); } catch {}
      const titleText = el.innerText || el.getAttribute('download') || el.getAttribute('alt') || el.getAttribute('title') || derivedName || 'فایل ضمیمه تکلیف';
      return [fileUrl, { title: clean(titleText, 240), url: fileUrl }];
    })).values()].filter(x => x.url && onlyLocalMoodleUrl(x.url));
    return {
      external_id: id,
      course_external_id: courseExternalId || courseIdFromBody(doc),
      course_name: courseName || '', title, description: desc, due_label: dueLabel,
      url, files
    };
  };
  const fetchMoodleDoc = async (url) => {
    if (!onlyLocalMoodleUrl(url)) throw new Error('لینک خارج از Moodle نادیده گرفته شد');
    const response = await fetch(url, { signal: AbortSignal.timeout(20000), credentials: 'include', redirect: 'follow' });
    if (!response.ok) throw new Error('خواندن یکی از صفحات Moodle ناموفق بود: ' + response.status);
    const finalUrl = response.url || url;
    if (!onlyLocalMoodleUrl(finalUrl)) throw new Error('تغییر مسیر خارج از Moodle شناسایی شد');
    const html = await response.text();
    return new DOMParser().parseFromString(html, 'text/html');
  };
  const getCourseActivities = (doc, course) => {
    const activities = [...doc.querySelectorAll('li.activity[data-for="cmitem"], li.activity[class*="modtype_"]')];
    const seen = new Set();
    const tasks = [];
    const resources = [];
    for (const node of activities) {
      const anchors = [...node.querySelectorAll('a[href]')];
      const a = anchors.find(x => /\/mod\/[a-z0-9_]+\/view\.php/i.test(x.getAttribute('href') || '')) || anchors[0];
      if (!a || !onlyLocalMoodleUrl(a.href)) continue;
      const href = a.href;
      if (seen.has(href)) continue;
      seen.add(href);
      const typeMatch = String(node.className || '').match(/modtype_([a-z0-9_]+)/i);
      const type = (typeMatch?.[1] || 'activity').toLowerCase();
      const nameEl = node.querySelector('.activityname .instancename, .activityname, .instancename');
      const title = clean(nameEl?.innerText || a.innerText || a.textContent || a.getAttribute('title') || 'فعالیت بدون عنوان', 240);
      const externalId = getId(href);
      if (type === 'assign' || href.includes('/mod/assign/view.php')) {
        tasks.push({ external_id: externalId, course_external_id: course.external_id, course_name: course.name, title, description: '', due_label: '', url: href });
      } else if (['resource', 'folder', 'file', 'page', 'url', 'book'].includes(type)) {
        const kind = /پاورپوینت|ارائه|presentation/i.test(title) ? 'presentation' : (type === 'file' ? 'file' : 'lecture');
        resources.push({ external_id: externalId || href, course_external_id: course.external_id, title, kind, url: href });
      }
    }
    // Moodle markup can vary between formats; this fallback still picks assignment URLs from a section.
    for (const a of doc.querySelectorAll('a[href*="/mod/assign/view.php?id="]')) {
      if (!onlyLocalMoodleUrl(a.href) || seen.has(a.href)) continue;
      seen.add(a.href);
      tasks.push({ external_id: getId(a.href), course_external_id: course.external_id, course_name: course.name, title: clean(a.innerText || a.title || 'تمرین دانشگاه', 240), description: '', due_label: '', url: a.href });
    }
    return { tasks, resources };
  };
  const resolveResourceUrl = async (resource) => {
    try {
      const response = await fetch(resource.url, { signal: AbortSignal.timeout(20000), credentials: 'include', redirect: 'follow' });
      if (!response.ok) return resource;
      const finalUrl = response.url || resource.url;
      if (!onlyLocalMoodleUrl(finalUrl)) return resource;
      if (finalUrl.includes('/pluginfile.php')) return { ...resource, url: finalUrl };
      const contentType = response.headers.get('content-type') || '';
      if (contentType.includes('text/html')) {
        const html = await response.text();
        const doc = new DOMParser().parseFromString(html, 'text/html');
        const fileLink = [...doc.querySelectorAll('a[href*="/pluginfile.php"]')].find(a => onlyLocalMoodleUrl(a.href));
        if (fileLink) return { ...resource, url: fileLink.href };
      }
    } catch {}
    return resource;
  };
  const runLimited = async (items, limit, worker) => {
    const out = new Array(items.length);
    let index = 0;
    const runners = Array.from({ length: Math.min(limit, items.length) }, async () => {
      while (true) {
        const i = index++;
        if (i >= items.length) break;
        try { out[i] = await worker(items[i], i); } catch (error) { out[i] = { error: String(error?.message || error) }; }
      }
    });
    await Promise.all(runners);
    return out;
  };

  const isMoodle = host === 'courses.aut.ac.ir';
  if (isMoodle) {
    result.platform = 'aut_moodle';
    const courses = [];
    const addCourse = (course) => {
      if (!course?.name || !course?.external_id) return;
      if (!courses.some(x => x.external_id === course.external_id)) courses.push(course);
    };
    const isDashboard = location.pathname.startsWith('/my/') || !!document.querySelector('[data-region="courses-view"]');
    const isAssignment = document.body?.id === 'page-mod-assign-view' || location.pathname.includes('/mod/assign/view.php');
    const isCourse = document.body?.id?.startsWith('page-course-view') || location.pathname.includes('/course/view.php');

    if (isDashboard) {
      for (const card of document.querySelectorAll('[data-region="courses-view"] [data-region="course-content"], [data-region="courses-view"] .course-card')) {
        const a = card.querySelector('a.coursename[href*="/course/view.php?id="], a[href*="/course/view.php?id="]');
        if (!a) continue;
        const id = card.getAttribute('data-course-id') || getId(a.href);
        const nameNode = a.querySelector('.multiline');
        const name = clean(nameNode?.getAttribute('title') || nameNode?.querySelector('[aria-hidden="true"]')?.innerText || a.getAttribute('title') || a.innerText, 180);
        addCourse({ external_id: id, name, url: a.href });
      }
      if (!courses.length) {
        for (const a of document.querySelectorAll('a[href*="/course/view.php?id="]')) {
          if (onlyLocalMoodleUrl(a.href)) addCourse({external_id:getId(a.href), name:clean(a.innerText,180), url:a.href});
        }
      }
    } else if (isCourse) {
      const id = courseIdFromBody();
      const name = clean(document.querySelector('#page-header h1, h1')?.innerText || pageTitle, 180);
      addCourse({ external_id: id, name, url: pageUrl });
    } else if (isAssignment) {
      const id = courseIdFromBody();
      const breadcrumbCourse = [...document.querySelectorAll('.breadcrumb a[href*="/course/view.php?id="]')].pop();
      addCourse({ external_id: id, name: clean(breadcrumbCourse?.innerText || '', 180), url: breadcrumbCourse?.href || '' });
      const task = parseAssignmentDoc(document, pageUrl, id, breadcrumbCourse?.innerText || '');
      if (task.external_id) result.tasks.push(task);
      for (const file of (task.files || [])) {
        result.resources.push({ external_id: file.url, course_external_id: task.course_external_id, title: file.title, kind: 'file', url: file.url });
      }
    }

    if (!isAssignment) {
      // On a dashboard, inspect each course page; on a course page, inspect only the open course.
      const pages = isDashboard ? courses.slice(0, 30) : (isCourse ? courses.slice(0, 1) : []);
      const pageResults = await runLimited(pages, 3, async course => {
        const doc = await fetchMoodleDoc(course.url);
        return getCourseActivities(doc, course);
      });
      const assignments = [];
      for (const r of pageResults) {
        if (!r || r.error) { result.incomplete=true; continue; }
        assignments.push(...r.tasks);
        result.resources.push(...r.resources);
      }
      const uniqueAssignments = [...new Map(assignments.filter(x => x.external_id).map(x => [x.external_id, x])).values()].slice(0, 40);
      if(courses.length>30 || assignments.length>40) result.incomplete=true;
      const details = await runLimited(uniqueAssignments, 4, async task => {
        const doc = await fetchMoodleDoc(task.url);
        return parseAssignmentDoc(doc, task.url, task.course_external_id, task.course_name);
      });
      for (let i = 0; i < details.length; i++) {
        const detail = details[i];
        if (!detail || detail.error) {
          result.incomplete=true;
        } else {
          result.tasks.push(detail);
          for (const f of detail.files || []) {
            result.resources.push({ external_id: f.url, course_external_id: detail.course_external_id, title: f.title, kind: 'file', url: f.url });
          }
        }
      }
    }
    result.courses = courses;
    result.tasks = [...new Map(result.tasks.filter(x => x.external_id).map(x => [x.external_id, x])).values()];
    result.resources = [...new Map(result.resources.filter(x => x.url).map(x => [x.url, x])).values()].slice(0, 200);
    result.preview_text = `${courses.length} درس شناسایی شد؛ ${result.tasks.length} تکلیف و ${result.resources.length} لینک منبع بررسی شد.`;
    return result;
  }


  result.preview_text = 'این صفحه در نسخه فعلی برای استخراج پشتیبانی نمی‌شود. برای شروع وارد Moodle دانشگاه شو.';
  return result;
}
)