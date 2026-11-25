(function() {
    'use strict';
    const editContext = {
        object_type: 'Task', // 'Task', 'Goal', 'RecurringTask', 'Tag'
        object: {
            id: 1,
            title: 'Design homepage mockup',
            priority: '4',
            description: 'Create a high-fidelity mockup for the new homepage including responsive breakpoints.',
            tags: ['1', '3'], // tag IDs
            due_date: '2026-08-20T14:30',
            start_date: '2026-08-15T09:00',
            reminder_enabled: true,
            reminder_type: 'custom',
            reminder_date: '2026-08-18T10:00',
            finished: false,
            created_at: '2026-08-10T08:00:00',
            updated_at: '2026-08-12T11:30:00',
            // For Goal
            status: 'in_progress',
            progress_percentage: 65,
            // For RecurringTask
            repeat_cycle: 'weekly',
            custom_repeat_cycle: 1,
            week_days: 1,
            month_days: null,
            end_of_the_cycle: '2026-12-31',
            is_active: true,
            // For Tag
            name: 'design',
            color: '#7c6df0',
        }
    };

    // ——— Populate form based on type ———
    function populateEditForm(context) {
        const type = context.object_type;
        const obj = context.object;

        // Set type badge
        document.getElementById('editTypeBadge').innerHTML = `<i class="fas fa-pen"></i> Edit ${type}`;
        document.getElementById('objectType').value = type;
        document.getElementById('objectId').value = obj.id || '';

        // Set title and meta
        let displayTitle = obj.title || obj.name || 'Untitled';
        document.getElementById('editTitle').textContent = `Editing: ${displayTitle}`;
        document.getElementById('editCreated').textContent = formatDate(obj.created_at);
        document.getElementById('editUpdated').textContent = formatDate(obj.updated_at);

        // Hide all field groups, then show the one matching type
        document.querySelectorAll('.field-group').forEach(el => el.style.display = 'none');
        const targetGroup = document.querySelector(`.field-group[data-type="${type}"]`);
        if (targetGroup) targetGroup.style.display = 'block';

        // ——— Populate fields based on type ———
        if (type === 'Task') {
            document.getElementById('taskTitle').value = obj.title || '';
            document.getElementById('taskPriority').value = obj.priority || '3';
            document.getElementById('taskDueDate').value = obj.due_date || '';
            document.getElementById('taskDescription').value = obj.description || '';
            document.getElementById('taskStartDate').value = obj.start_date || '';
            // Tags multi-select
            const tagSelect = document.getElementById('taskTags');
            if (obj.tags && Array.isArray(obj.tags)) {
                Array.from(tagSelect.options).forEach(opt => {
                    opt.selected = obj.tags.includes(opt.value);
                });
            }
            document.getElementById('taskReminderEnabled').checked = obj.reminder_enabled || false;
            document.getElementById('taskReminderType').value = obj.reminder_type || 'none';
            document.getElementById('taskReminderDate').value = obj.reminder_date || '';
            document.getElementById('taskFinished').checked = obj.finished || false;

            // Toggle reminder fields visibility
            toggleReminderFields(obj.reminder_enabled || false);
        } else if (type === 'Goal') {
            document.getElementById('goalTitle').value = obj.title || '';
            document.getElementById('goalStatus').value = obj.status || 'pending';
            document.getElementById('goalPriority').value = obj.priority || '2';
            document.getElementById('goalDescription').value = obj.description || '';
            document.getElementById('goalStartDate').value = obj.start_date || '';
            document.getElementById('goalDueDate').value = obj.due_date || '';
            // Tags
            const tagSelect = document.getElementById('goalTags');
            if (obj.tags && Array.isArray(obj.tags)) {
                Array.from(tagSelect.options).forEach(opt => {
                    opt.selected = obj.tags.includes(opt.value);
                });
            }
        } else if (type === 'RecurringTask') {
            document.getElementById('recurringCycle').value = obj.repeat_cycle || 'daily';
            document.getElementById('recurringCustomInterval').value = obj.custom_repeat_cycle || 1;
            document.getElementById('recurringWeekDays').value = obj.week_days || '';
            document.getElementById('recurringMonthDays').value = obj.month_days || '';
            document.getElementById('recurringEndDate').value = obj.end_of_the_cycle || '';
            document.getElementById('recurringIsActive').checked = obj.is_active !== undefined ? obj.is_active :
            true;
            // Update recurring hints
            updateRecurringHints(obj.repeat_cycle || 'daily');
        } else if (type === 'Tag') {
            document.getElementById('tagName').value = obj.name || '';
            document.getElementById('tagColor').value = obj.color || '#7c6df0';
        }
    }

    // ——— Helper: format date ———
    function formatDate(dateStr) {
        if (!dateStr) return '—';
        const date = new Date(dateStr);
        if (isNaN(date.getTime())) return dateStr;
        return date.toLocaleString('en-US', {
            year: 'numeric',
            month: 'short',
            day: 'numeric',
            hour: '2-digit',
            minute: '2-digit'
        });
    }

    // ——— Toggle reminder fields ———
    function toggleReminderFields(enabled) {
        const fields = document.getElementById('taskReminderFields');
        if (!fields) return;
        fields.style.opacity = enabled ? '1' : '0.4';
        fields.querySelectorAll('select, input').forEach(el => {
            el.disabled = !enabled;
        });
    }

    // ——— Recurring cycle field hints ———
    function updateRecurringHints(cycle) {
        const weekGroup = document.getElementById('recurringWeekGroup');
        const monthGroup = document.getElementById('recurringMonthGroup');
        if (!weekGroup || !monthGroup) return;
        const weekInput = weekGroup.querySelector('input');
        const monthInput = monthGroup.querySelector('input');
        if (cycle === 'weekly') {
            weekGroup.style.display = 'block';
            weekInput.required = true;
            weekInput.placeholder = 'e.g. 1=Mon (required)';
            monthGroup.style.display = 'block';
            monthInput.required = false;
            monthInput.placeholder = 'e.g. 15';
        } else if (cycle === 'monthly') {
            monthGroup.style.display = 'block';
            monthInput.required = true;
            monthInput.placeholder = 'e.g. 15 (required)';
            weekGroup.style.display = 'block';
            weekInput.required = false;
            weekInput.placeholder = 'e.g. 1=Mon';
        } else {
            weekGroup.style.display = 'block';
            monthGroup.style.display = 'block';
            weekInput.required = false;
            monthInput.required = false;
            weekInput.placeholder = 'e.g. 1=Mon';
            monthInput.placeholder = 'e.g. 15';
        }
    }

    // ——— Event listeners ———
    // Reminder checkbox
    const reminderCheck = document.getElementById('taskReminderEnabled');
    if (reminderCheck) {
        reminderCheck.addEventListener('change', function() {
            toggleReminderFields(this.checked);
        });
    }

    // Recurring cycle change
    const cycleSelect = document.getElementById('recurringCycle');
    if (cycleSelect) {
        cycleSelect.addEventListener('change', function() {
            updateRecurringHints(this.value);
        });
    }

    // ——— Form submit handler (demo) ———
    function handleEditSubmit(e) {
        e.preventDefault();
        const form = e.target;
        const formData = new FormData(form);
        const data = {};
        for (let [key, value] of formData.entries()) {
            if (key === 'csrfmiddlewaretoken') continue;
            if (key === 'tags' || key === 'tag') {
                if (!data[key]) data[key] = [];
                data[key].push(value);
            } else {
                data[key] = value;
            }
        }
        alert(`✅ ${formData.get('object_type')} updated successfully!\n\n` +
            JSON.stringify(data, null, 2)
            .replace(/{/g, '')
            .replace(/}/g, '')
            .replace(/"/g, '')
            .replace(/,/g, '\n')
        );
        // In real app, you'd submit the form or use AJAX
    }

    // Attach submit handler
    document.getElementById('editForm').addEventListener('submit', handleEditSubmit);

    // ——— Initialize with sample data ———
    populateEditForm(editContext);

    // ——— Allow switching demo types via console ———
    console.log('💡 To test other types, run:');
    console.log('  window.setEditType("Goal")');
    console.log('  window.setEditType("RecurringTask")');
    console.log('  window.setEditType("Tag")');
    console.log('Sample data is in editContext.object.');

    window.setEditType = function(type) {
        const sampleData = {
            Task: {
                id: 2,
                title: 'Review pull requests',
                priority: '5',
                description: 'Go through all open PRs and provide feedback.',
                tags: ['4'],
                due_date: '2026-08-18T17:00',
                start_date: '2026-08-16T09:00',
                reminder_enabled: true,
                reminder_type: 'before',
                reminder_date: '2026-08-18T12:00',
                finished: false,
                created_at: '2026-08-14T10:00:00',
                updated_at: '2026-08-15T08:30:00'
            },
            Goal: {
                id: 3,
                title: 'Launch Q3 marketing campaign',
                status: 'in_progress',
                priority: '3',
                description: 'Coordinate with design and content teams for the campaign launch.',
                tags: ['2', '5'],
                start_date: '2026-08-01',
                due_date: '2026-09-30',
                created_at: '2026-07-28T09:00:00',
                updated_at: '2026-08-12T14:00:00'
            },
            RecurringTask: {
                id: 4,
                repeat_cycle: 'monthly',
                custom_repeat_cycle: 1,
                week_days: null,
                month_days: 15,
                end_of_the_cycle: '2026-12-31',
                is_active: true,
                created_at: '2026-08-01T08:00:00',
                updated_at: '2026-08-01T08:00:00'
            },
            Tag: {
                id: 6,
                name: 'backend',
                color: '#34d399',
                created_at: '2026-08-01T08:00:00',
                updated_at: '2026-08-01T08:00:00'
            }
        };
        const newObj = sampleData[type];
        if (!newObj) return;
        const newContext = {
            object_type: type,
            object: newObj
        };
        populateEditForm(newContext);
        console.log(`✅ Switched to ${type} demo`);
    };

})();
