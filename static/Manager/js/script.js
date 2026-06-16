// ==================== دیتای نمونه (شبیه‌سازی دیتابیس) ====================
let tasks = [
    {
        id: 1,
        title: "تکمیل پروژه مدیریت تسک",
        description: "بخش reminder و notification رو کامل کن و تست کن.",
        priority: "5",
        status: "pending", // pending, completed
        tags: ["پروژه", "جنگو"],
        due_date: "2025-01-20T18:00",
        start_date: "2025-01-15T09:00",
        reminder_enabled: true,
        reminder_type: "before",
        reminder_date: null,
        created_at: "2025-01-10T10:00",
        completed_at: null
    },
    {
        id: 2,
        title: "طراحی دیتابیس",
        description: "مدل‌های Tag و Task رو با روابط درست طراحی کن.",
        priority: "4",
        status: "pending",
        tags: ["طراحی", "دیتابیس"],
        due_date: "2025-01-18T12:00",
        start_date: "2025-01-12T10:00",
        reminder_enabled: true,
        reminder_type: "custom",
        reminder_date: "2025-01-17T09:00",
        created_at: "2025-01-11T14:00",
        completed_at: null
    },
    {
        id: 3,
        title: "جلسه تیم توسعه",
        description: "بررسی پیشرفت کار و برنامه‌ریزی هفته آینده",
        priority: "2",
        status: "completed",
        tags: ["جلسه", "تیم"],
        due_date: "2025-01-15T15:00",
        start_date: null,
        reminder_enabled: false,
        reminder_type: "none",
        reminder_date: null,
        created_at: "2025-01-13T08:00",
        completed_at: "2025-01-15T15:30"
    },
    {
        id: 4,
        title: "آموزش جاوااسکریپت",
        description: "مبانی async/await و fetch رو یاد بگیر.",
        priority: "3",
        status: "pending",
        tags: ["یادگیری", "جاوااسکریپت"],
        due_date: "2025-01-22T20:00",
        start_date: null,
        reminder_enabled: true,
        reminder_type: "before",
        reminder_date: null,
        created_at: "2025-01-14T16:00",
        completed_at: null
    },
    {
        id: 5,
        title: "رفع باگ امنیتی",
        description: "باگ XSS در فرم ورودی رو fix کن.",
        priority: "5",
        status: "pending",
        tags: ["بک‌اند", "امنیت"],
        due_date: "2025-01-16T10:00",
        start_date: "2025-01-15T08:00",
        reminder_enabled: true,
        reminder_type: "custom",
        reminder_date: "2025-01-15T18:00",
        created_at: "2025-01-14T11:00",
        completed_at: null
    }
];

let tags = [
    { id: 1, name: "پروژه", color: "#8b5cf6" },
    { id: 2, name: "جنگو", color: "#10b981" },
    { id: 3, name: "طراحی", color: "#f59e0b" },
    { id: 4, name: "دیتابیس", color: "#3b82f6" },
    { id: 5, name: "جلسه", color: "#ec4899" },
    { id: 6, name: "تیم", color: "#06b6d4" },
    { id: 7, name: "یادگیری", color: "#a855f7" },
    { id: 8, name: "جاوااسکریپت", color: "#eab308" },
    { id: 9, name: "بک‌اند", color: "#ef4444" },
    { id: 10, name: "امنیت", color: "#22c55e" }
];

let currentView = "all";
let currentEditingId = null;
let deleteTargetId = null;

// ==================== توابع کمکی ====================
function formatDateTime(dateStr) {
    if (!dateStr) return "نامشخص";
    const date = new Date(dateStr);
    return `${date.toLocaleDateString('fa-IR')} ${date.toLocaleTimeString('fa-IR', { hour: '2-digit', minute: '2-digit' })}`;
}

function isOverdue(dueDate, status) {
    if (status === "completed") return false;
    const due = new Date(dueDate);
    const now = new Date();
    return due < now;
}

function getPriorityLabel(priority) {
    const labels = {
        "1": "📋 نه فوری نه مهم",
        "2": "⏰ فوری، غیر مهم",
        "3": "🗂️ خنثی",
        "4": "📌 مهم، غیر فوری",
        "5": "⚡ فوری و مهم"
    };
    return labels[priority] || "نامشخص";
}

function getPriorityClass(priority) {
    return `priority-${priority}`;
}

function getStatusText(status) {
    return status === "completed" ? "تکمیل شده" : "در انتظار";
}

// ==================== آمار ====================
function updateStats() {
    const total = tasks.length;
    const completed = tasks.filter(t => t.status === "completed").length;
    const pending = total - completed;
    const overdue = tasks.filter(t => t.status !== "completed" && isOverdue(t.due_date, t.status)).length;
    
    document.getElementById("totalCount").innerText = total;
    document.getElementById("completedCount").innerText = completed;
    document.getElementById("pendingCount").innerText = pending;
    document.getElementById("overdueCount").innerText = overdue;
}

// ==================== فیلتر و نمایش تسک‌ها ====================
function filterTasks() {
    let filtered = [...tasks];
    
    // فیلتر بر اساس view
    const now = new Date();
    const today = new Date().toDateString();
    const tomorrow = new Date(Date.now() + 86400000).toDateString();
    
    if (currentView === "today") {
        filtered = filtered.filter(t => new Date(t.due_date).toDateString() === today);
    } else if (currentView === "tomorrow") {
        filtered = filtered.filter(t => new Date(t.due_date).toDateString() === tomorrow);
    } else if (currentView === "week") {
        const weekEnd = new Date(now.getTime() + 7 * 86400000);
        filtered = filtered.filter(t => new Date(t.due_date) <= weekEnd && t.status !== "completed");
    } else if (currentView === "overdue") {
        filtered = filtered.filter(t => t.status !== "completed" && isOverdue(t.due_date, t.status));
    } else if (currentView === "completed") {
        filtered = filtered.filter(t => t.status === "completed");
    }
    
    // فیلتر اولویت
    const priorityFilter = document.getElementById("priorityFilter").value;
    if (priorityFilter !== "all") {
        filtered = filtered.filter(t => t.priority === priorityFilter);
    }
    
    // فیلتر تگ
    const tagFilter = document.getElementById("tagFilter").value;
    if (tagFilter !== "all") {
        filtered = filtered.filter(t => t.tags.includes(tagFilter));
    }
    
    // فیلتر یادآور
    const reminderFilter = document.getElementById("reminderFilter").value;
    if (reminderFilter === "enabled") {
        filtered = filtered.filter(t => t.reminder_enabled === true);
    } else if (reminderFilter === "disabled") {
        filtered = filtered.filter(t => t.reminder_enabled === false);
    }
    
    // مرتب‌سازی
    const sortBy = document.getElementById("sortFilter").value;
    filtered.sort((a, b) => {
        if (sortBy === "due_date") return new Date(a.due_date) - new Date(b.due_date);
        if (sortBy === "priority") return b.priority - a.priority;
        if (sortBy === "created") return new Date(b.created_at) - new Date(a.created_at);
        if (sortBy === "title") return a.title.localeCompare(b.title);
        return 0;
    });
    
    renderTasks(filtered);
}

function renderTasks(taskList) {
    const container = document.getElementById("tasksContainer");
    
    if (taskList.length === 0) {
        container.innerHTML = `
            <div class="empty-state">
                <div class="empty-state-icon">📭</div>
                <h3>هیچ تسکی پیدا نشد!</h3>
                <p>یک تسک جدید بساز یا فیلترها رو تغییر بده.</p>
                <button class="btn-primary" id="emptyCreateBtn">+ ساختن تسک جدید</button>
            </div>
        `;
        const emptyBtn = document.getElementById("emptyCreateBtn");
        if (emptyBtn) emptyBtn.onclick = () => openCreateModal();
        return;
    }
    
    container.innerHTML = taskList.map(task => `
        <div class="task-card" data-task-id="${task.id}">
            <div class="task-header">
                <div class="task-title-section">
                    <input type="checkbox" class="task-checkbox" 
                           ${task.status === "completed" ? "checked" : ""}
                           onchange="toggleTaskStatus(${task.id}, this.checked)">
                    <a href="#" class="task-title ${task.status === "completed" ? "completed" : ""}" 
                       onclick="openDetailModal(${task.id}); return false;">
                        ${escapeHtml(task.title)}
                    </a>
                </div>
                <div class="priority-badge ${getPriorityClass(task.priority)}">
                    ${getPriorityLabel(task.priority)}
                </div>
            </div>
            
            ${task.description ? `<p class="task-description">${escapeHtml(task.description.substring(0, 100))}${task.description.length > 100 ? '...' : ''}</p>` : ''}
            
            ${task.tags.length > 0 ? `
                <div class="task-tags">
                    ${task.tags.map(tagName => {
                        const tag = tags.find(t => t.name === tagName);
                        const color = tag ? tag.color : "#6b7280";
                        return `<span class="task-tag" style="border-right: 3px solid ${color};">🏷️ ${escapeHtml(tagName)}</span>`;
                    }).join('')}
                </div>
            ` : ''}
            
            <div class="task-meta">
                <span class="meta-item">📅 سررسید: ${formatDateTime(task.due_date)}</span>
                ${task.start_date ? `<span class="meta-item">▶️ شروع: ${formatDateTime(task.start_date)}</span>` : ''}
                ${isOverdue(task.due_date, task.status) && task.status !== "completed" ? 
                    `<span class="meta-item overdue">⚠️ تاریخ گذشته</span>` : ''}
                ${task.reminder_enabled ? 
                    `<span class="meta-item reminder">🔔 یادآور فعال</span>` : ''}
            </div>
            
            <div class="task-actions">
                <button class="btn-icon btn-edit" onclick="openEditModal(${task.id})">✏️ ویرایش</button>
                <button class="btn-icon btn-delete" onclick="openDeleteModal(${task.id})">🗑️ حذف</button>
                ${task.status !== "completed" ? 
                    `<button class="btn-icon btn-complete" onclick="toggleTaskStatus(${task.id}, true)">✅ انجام شد</button>` :
                    `<button class="btn-icon btn-restore" onclick="toggleTaskStatus(${task.id}, false)">↩️ بازگردانی</button>`
                }
            </div>
        </div>
    `).join('');
}

// ==================== CRUD عملیات ====================
function createTask(taskData) {
    const newId = Math.max(...tasks.map(t => t.id), 0) + 1;
    const newTask = {
        id: newId,
        title: taskData.title,
        description: taskData.description || "",
        priority: taskData.priority,
        status: "pending",
        tags: taskData.tags || [],
        due_date: taskData.due_date || new Date().toISOString().slice(0, 16),
        start_date: taskData.start_date || null,
        reminder_enabled: taskData.reminder_enabled || false,
        reminder_type: taskData.reminder_type || "none",
        reminder_date: taskData.reminder_date || null,
        created_at: new Date().toISOString().slice(0, 16),
        completed_at: null
    };
    tasks.push(newTask);
    updateStats();
    filterTasks();
    showToast("تسک با موفقیت ساخته شد!", "success");
}

function updateTask(id, taskData) {
    const index = tasks.findIndex(t => t.id === id);
    if (index !== -1) {
        tasks[index] = {
            ...tasks[index],
            title: taskData.title,
            description: taskData.description || "",
            priority: taskData.priority,
            tags: taskData.tags || [],
            due_date: taskData.due_date || tasks[index].due_date,
            start_date: taskData.start_date || null,
            reminder_enabled: taskData.reminder_enabled || false,
            reminder_type: taskData.reminder_type || "none",
            reminder_date: taskData.reminder_date || null
        };
        updateStats();
        filterTasks();
        showToast("تسک با موفقیت بروزرسانی شد!", "success");
    }
}

function deleteTask(id) {
    tasks = tasks.filter(t => t.id !== id);
    updateStats();
    filterTasks();
    showToast("تسک حذف شد!", "info");
}

function toggleTaskStatus(id, completed) {
    const task = tasks.find(t => t.id === id);
    if (task) {
        task.status = completed ? "completed" : "pending";
        task.completed_at = completed ? new Date().toISOString().slice(0, 16) : null;
        updateStats();
        filterTasks();
        showToast(completed ? "تسک انجام شد! 🎉" : "تسک بازگردانی شد.", "success");
    }
}

// ==================== مودال‌ها ====================
function openCreateModal() {
    currentEditingId = null;
    document.getElementById("modalTitle").innerText = "✨ تسک جدید";
    document.getElementById("taskForm").reset();
    document.getElementById("taskId").value = "";
    document.getElementById("reminderFields").style.display = "none";
    document.getElementById("taskModal").classList.add("active");
}

function openEditModal(id) {
    const task = tasks.find(t => t.id === id);
    if (!task) return;
    
    currentEditingId = id;
    document.getElementById("modalTitle").innerText = "✏️ ویرایش تسک";
    document.getElementById("taskId").value = task.id;
    document.getElementById("taskTitle").value = task.title;
    document.getElementById("taskDescription").value = task.description || "";
    document.getElementById("taskPriority").value = task.priority;
    document.getElementById("taskDueDate").value = task.due_date;
    document.getElementById("taskStartDate").value = task.start_date || "";
    document.getElementById("taskReminderEnabled").checked = task.reminder_enabled;
    
    // انتخاب تگ‌ها
    const tagSelect = document.getElementById("taskTags");
    Array.from(tagSelect.options).forEach(opt => {
        opt.selected = task.tags.includes(opt.value);
    });
    
    if (task.reminder_enabled) {
        document.getElementById("reminderFields").style.display = "flex";
        document.getElementById("taskReminderType").value = task.reminder_type;
        if (task.reminder_type === "custom" && task.reminder_date) {
            document.getElementById("customReminderDateGroup").style.display = "block";
            document.getElementById("taskReminderDate").value = task.reminder_date;
        }
    } else {
        document.getElementById("reminderFields").style.display = "none";
    }
    
    document.getElementById("taskModal").classList.add("active");
}

function openDeleteModal(id) {
    deleteTargetId = id;
    const task = tasks.find(t => t.id === id);
    document.getElementById("deleteMessage").innerHTML = `آیا از حذف تسک <strong>"${task?.title}"</strong> مطمئنی؟`;
    document.getElementById("deleteModal").classList.add("active");
}

function closeModals() {
    document.getElementById("taskModal").classList.remove("active");
    document.getElementById("deleteModal").classList.remove("active");
    currentEditingId = null;
    deleteTargetId = null;
}

// ==================== یادآور فیلدها ====================
function setupReminderFields() {
    const reminderEnabled = document.getElementById("taskReminderEnabled");
    const reminderFields = document.getElementById("reminderFields");
    const reminderType = document.getElementById("taskReminderType");
    const customDateGroup = document.getElementById("customReminderDateGroup");
    
    reminderEnabled.addEventListener("change", (e) => {
        reminderFields.style.display = e.target.checked ? "flex" : "none";
    });
    
    reminderType.addEventListener("change", (e) => {
        customDateGroup.style.display = e.target.value === "custom" ? "block" : "none";
    });
}

// ==================== تگ‌ها ====================
function loadTags() {
    const tagsList = document.getElementById("tagsList");
    const tagFilter = document.getElementById("tagFilter");
    const taskTags = document.getElementById("taskTags");
    
    tagsList.innerHTML = tags.map(tag => `
        <a href="#" class="tag-badge" style="border-color: ${tag.color};" data-tag="${tag.name}">
            <span class="tag-color-dot" style="background: ${tag.color};"></span>
            ${escapeHtml(tag.name)}
        </a>
    `).join('');
    
    tagFilter.innerHTML = '<option value="all">همه تگ‌ها</option>' + 
        tags.map(tag => `<option value="${escapeHtml(tag.name)}">🏷️ ${escapeHtml(tag.name)}</option>`).join('');
    
    taskTags.innerHTML = tags.map(tag => 
        `<option value="${escapeHtml(tag.name)}" style="color: ${tag.color};">🏷️ ${escapeHtml(tag.name)}</option>`
    ).join('');
    
    // رویداد کلیک روی تگ‌ها
    document.querySelectorAll(".tag-badge").forEach(el => {
        el.addEventListener("click", (e) => {
            e.preventDefault();
            const tagName = el.dataset.tag;
            document.getElementById("tagFilter").value = tagName;
            filterTasks();
        });
    });
}

// ==================== view navigation ====================
function setupNavigation() {
    document.querySelectorAll(".nav-item").forEach(item => {
        item.addEventListener("click", (e) => {
            e.preventDefault();
            document.querySelectorAll(".nav-item").forEach(nav => nav.classList.remove("active"));
            item.classList.add("active");
            
            const view = item.dataset.view;
            currentView = view;
            
            const titles = {
                all: { title: "همه تسک‌ها", subtitle: "مدیریت هوشمند کارهای روزانه" },
                today: { title: "تسک‌های امروز", subtitle: "کارهایی که باید امروز انجام بشن" },
                tomorrow: { title: "تسک‌های فردا", subtitle: "برنامه‌ریزی برای فردا" },
                week: { title: "این هفته", subtitle: "تسک‌های این هفته" },
                overdue: { title: "تاریخ گذشته", subtitle: "تسک‌هایی که از موعدشون گذشته" },
                completed: { title: "تکمیل شده‌ها", subtitle: "تسک‌هایی که انجام شدن 🎉" }
            };
            
            const t = titles[view] || titles.all;
            document.getElementById("pageTitle").innerText = t.title;
            document.getElementById("pageSubtitle").innerText = t.subtitle;
            
            filterTasks();
        });
    });
}

// ==================== toast notification ====================
function showToast(message, type = "info") {
    const toast = document.createElement("div");
    toast.className = `toast-notification toast-${type}`;
    toast.innerHTML = `
        <span>${type === "success" ? "✅" : type === "error" ? "❌" : "ℹ️"}</span>
        <span>${message}</span>
    `;
    document.body.appendChild(toast);
    setTimeout(() => {
        toast.remove();
    }, 3000);
}

// ==================== escape html ====================
function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
}

// ==================== event listeners ====================
function setupEventListeners() {
    document.getElementById("openCreateModalBtn").addEventListener("click", openCreateModal);
    document.getElementById("closeModalBtn").addEventListener("click", closeModals);
    document.getElementById("cancelModalBtn").addEventListener("click", closeModals);
    document.getElementById("closeDeleteModalBtn").addEventListener("click", closeModals);
    document.getElementById("cancelDeleteBtn").addEventListener("click", closeModals);
    document.getElementById("confirmDeleteBtn").addEventListener("click", () => {
        if (deleteTargetId) {
            deleteTask(deleteTargetId);
            closeModals();
        }
    });
    
    document.getElementById("priorityFilter").addEventListener("change", filterTasks);
    document.getElementById("tagFilter").addEventListener("change", filterTasks);
    document.getElementById("reminderFilter").addEventListener("change", filterTasks);
    document.getElementById("sortFilter").addEventListener("change", filterTasks);
    
    document.getElementById("quickAddBtn").addEventListener("click", () => {
        const title = document.getElementById("quickTaskTitle").value.trim();
        if (title) {
            createTask({
                title: title,
                description: "",
                priority: "3",
                tags: [],
                due_date: new Date().toISOString().slice(0, 16),
                reminder_enabled: false,
                reminder_type: "none",
                reminder_date: null
            });
            document.getElementById("quickTaskTitle").value = "";
        } else {
            showToast("لطفاً عنوان تسک رو وارد کن!", "error");
        }
    });
    
    document.getElementById("taskForm").addEventListener("submit", (e) => {
        e.preventDefault();
        
        const tagsSelect = document.getElementById("taskTags");
        const selectedTags = Array.from(tagsSelect.selectedOptions).map(opt => opt.value);
        
        const taskData = {
            title: document.getElementById("taskTitle").value,
            description: document.getElementById("taskDescription").value,
            priority: document.getElementById("taskPriority").value,
            tags: selectedTags,
            due_date: document.getElementById("taskDueDate").value,
            start_date: document.getElementById("taskStartDate").value || null,
            reminder_enabled: document.getElementById("taskReminderEnabled").checked,
            reminder_type: document.getElementById("taskReminderType").value,
            reminder_date: document.getElementById("taskReminderDate").value || null
        };
        
        if (currentEditingId) {
            updateTask(currentEditingId, taskData);
        } else {
            createTask(taskData);
        }
        
        closeModals();
    });
}

// ==================== initialization ====================
function init() {
    loadTags();
    setupNavigation();
    setupEventListeners();
    setupReminderFields();
    updateStats();
    filterTasks();
}

init();