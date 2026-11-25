(function() {
    'use strict';

    // ——— This script simulates receiving context from Django.
    // In a real template, you'd use Django template variables.
    // For demo, we'll use a sample object. You can change the data below.

    // Sample data – replace with your actual context variables.
    // In Django, you'd have: {{ object }} and {{ object_type }}.
    const context = {
        object_type: 'Task', // 'Task', 'Goal', 'RecurringTask', 'Tag'
        object: {
            // For Task
            id: 1,
            title: 'Design homepage mockup',
            priority: '4',
            description: 'Create a high-fidelity mockup for the new homepage including responsive breakpoints.',
            tags: [
                { name: 'design', color: '#7c6df0' },
                { name: 'urgent', color: '#f87171' }
            ],
            due_date: '2026-08-20T14:30:00',
            start_date: '2026-08-15T09:00:00',
            reminder_enabled: true,
            reminder_type: 'custom',
            reminder_date: '2026-08-18T10:00:00',
            finished: false,
            created_at: '2026-08-10T08:00:00',
            updated_at: '2026-08-12T11:30:00',
            completed_at: null,
            estimated_minutes: 120,
            spent_minutes: 45,
            parent_task: null,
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
            // common
            user: { username: 'john_doe' }
        }
    };

    // ——— Render function ———
    function renderDetail(data) {
        const type = data.object_type;
        const obj = data.object;

        // Set type badge
        document.getElementById('objectTypeLabel').textContent = type;

        // Set title
        let title = obj.title || obj.name || 'Untitled';
        document.getElementById('objectTitle').textContent = title;

        // Set created/updated
        document.getElementById('createdAt').textContent = formatDate(obj.created_at);
        document.getElementById('updatedAt').textContent = formatDate(obj.updated_at);

        // Set status badge
        const statusBadge = document.getElementById('objectStatus');
        let statusText = '';
        let statusClass = '';
        if (type === 'Task') {
            statusText = obj.finished ? 'Completed' : 'Pending';
            statusClass = obj.finished ? 'done' : '';
        } else if (type === 'Goal') {
            const statusMap = {
                'pending': 'Pending',
                'in_progress': 'In Progress',
                'completed': 'Completed',
                'canceled': 'Canceled',
                'postponed': 'Postponed'
            };
            statusText = statusMap[obj.status] || obj.status;
            if (obj.status === 'completed') statusClass = 'done';
        } else if (type === 'RecurringTask') {
            statusText = obj.is_active ? 'Active' : 'Inactive';
            statusClass = obj.is_active ? 'done' : '';
        } else if (type === 'Tag') {
            statusText = 'Tag';
            statusClass = '';
        }
        statusBadge.textContent = statusText;
        statusBadge.className = 'status-badge ' + statusClass;

        // Build field grid
        const grid = document.getElementById('fieldGrid');
        grid.innerHTML = ''; // clear

        // Helper to add a field
        function addField(label, value, fullWidth = false) {
            if (value === null || value === undefined || value === '') value = '—';
            const div = document.createElement('div');
            div.className = 'field-group' + (fullWidth ? ' full-width' : '');
            const labelEl = document.createElement('span');
            labelEl.className = 'label';
            labelEl.textContent = label;
            const valueEl = document.createElement('span');
            valueEl.className = 'value';
            if (typeof value === 'string' && value.includes('<')) {
                valueEl.innerHTML = value;
            } else {
                valueEl.textContent = value;
            }
            div.appendChild(labelEl);
            div.appendChild(valueEl);
            grid.appendChild(div);
        }

        // ——— Render based on type ———
        if (type === 'Task') {
            // Priority
            const priorityMap = {
                '1': '📋 Neither',
                '2': '⏰ Urgent, not important',
                '3': '🗂️ Neither urgent nor important',
                '4': '📌 Important, not urgent',
                '5': '⚡ Urgent & Important'
            };
            addField('Priority', priorityMap[obj.priority] || obj.priority);

            // Description
            addField('Description', obj.description || 'No description', true);

            // Due date
            addField('Due Date', formatDate(obj.due_date));

            // Start date
            addField('Start Date', formatDate(obj.start_date));

            // Tags
            let tagsHtml = '';
            if (obj.tags && obj.tags.length) {
                obj.tags.forEach(tag => {
                    tagsHtml += `<span class="tag-chip"><span class="color-dot" style="background:${tag.color || '#7c6df0'};"></span>${tag.name}</span>`;
                });
            } else {
                tagsHtml = '—';
            }
            addField('Tags', tagsHtml);

            // Reminder
            let reminderHtml = '';
            if (obj.reminder_enabled) {
                reminderHtml = `<span class="reminder-indicator enabled"><i class="fas fa-bell"></i> Enabled</span>`;
                reminderHtml += ` (${obj.reminder_type})`;
                if (obj.reminder_date) {
                    reminderHtml += ` · ${formatDate(obj.reminder_date)}`;
                }
            } else {
                reminderHtml = `<span class="reminder-indicator disabled"><i class="fas fa-bell-slash"></i> Disabled</span>`;
            }
            addField('Reminder', reminderHtml);

            // Finished
            addField('Finished', obj.finished ? '✅ Yes' : '❌ No');

            // Completed at
            addField('Completed At', formatDate(obj.completed_at));

            // Estimated / Spent minutes
            addField('Estimated Minutes', obj.estimated_minutes ? obj.estimated_minutes + ' min' : '—');
            addField('Spent Minutes', obj.spent_minutes ? obj.spent_minutes + ' min' : '0 min');

            // Parent task
            addField('Parent Task', obj.parent_task ? `#${obj.parent_task}` : 'None');

        } else if (type === 'Goal') {
            // Status
            const statusMap = {
                'pending': 'Pending',
                'in_progress': 'In Progress',
                'completed': 'Completed',
                'canceled': 'Canceled',
                'postponed': 'Postponed'
            };
            addField('Status', statusMap[obj.status] || obj.status);

            // Priority
            const priorityMap = { '1': 'Low', '2': 'Medium', '3': 'High', '4': 'Urgent' };
            addField('Priority', priorityMap[obj.priority] || obj.priority);

            // Description
            addField('Description', obj.description || 'No description', true);

            // Start date
            addField('Start Date', formatDate(obj.start_date));

            // Due date
            addField('Due Date', formatDate(obj.due_date));

            // Tags
            let tagsHtml = '';
            if (obj.tags && obj.tags.length) {
                obj.tags.forEach(tag => {
                    tagsHtml += `<span class="tag-chip"><span class="color-dot" style="background:${tag.color || '#7c6df0'};"></span>${tag.name}</span>`;
                });
            } else {
                tagsHtml = '—';
            }
            addField('Tags', tagsHtml);

            // Progress (show progress bar)
            if (obj.progress_percentage !== undefined) {
                const progressSection = document.getElementById('goalProgressSection');
                progressSection.style.display = 'block';
                document.getElementById('goalProgressText').textContent = obj.progress_percentage + '%';
                document.getElementById('goalProgressBar').style.width = obj.progress_percentage + '%';
            }

            // Show progress in field as well
            addField('Progress', obj.progress_percentage + '%');

        } else if (type === 'RecurringTask') {
            // Repeat cycle
            addField('Repeat Cycle', obj.repeat_cycle ? obj.repeat_cycle.charAt(0).toUpperCase() + obj.repeat_cycle.slice(1) : '—');

            // Custom repeat interval
            addField('Custom Interval', obj.custom_repeat_cycle ? obj.custom_repeat_cycle + ' days' : '—');

            // Week days
            addField('Week Days', obj.week_days || '—');

            // Month days
            addField('Month Days', obj.month_days || '—');

            // End of cycle
            addField('End of Cycle', formatDate(obj.end_of_the_cycle));

            // Active
            addField('Active', obj.is_active ? '✅ Yes' : '❌ No');

            // Associated task (link)
            if (obj.task) {
                const linkDiv = document.getElementById('recurringTaskLink');
                linkDiv.style.display = 'block';
                linkDiv.querySelector('a').href = `#task-${obj.task.id}`; // demo
            }

        } else if (type === 'Tag') {
            // Name
            addField('Name', obj.name || '—');

            // Color (show swatch)
            const color = obj.color || '#7c6df0';
            addField('Color', `<span style="display:inline-block;width:24px;height:24px;border-radius:50%;background:${color};border:1px solid rgba(255,255,255,0.1);vertical-align:middle;"></span> ${color}`);

            // Associated tasks count? (optional)
            addField('Tasks Count', obj.tasks_count || '—');
        }

        // If description wasn't added explicitly (like for recurring or tag), we add a generic description field
        if (type !== 'Task' && type !== 'Goal') {
            // check if description field exists in object
            if (obj.description) {
                addField('Description', obj.description, true);
            }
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

    // ——— Simulate receiving context from Django ———
    // In a real template, you'd have:
    // const context = {
    //     object_type: '{{ object_type }}',
    //     object: {{ object|json_script:"object-data" }}
    // };
    // But for demo, we use the sample above.

    // You can change the context data by modifying the 'context' object above.
    // To test different types, change context.object_type and adjust object fields accordingly.

    renderDetail(context);

    // ——— For demo: allow switching between types via console ———
    console.log('💡 To test other types, run:');
    console.log('  window.setDemoType("Goal")');
    console.log('  window.setDemoType("RecurringTask")');
    console.log('  window.setDemoType("Tag")');
    console.log('Available sample data for each type is in the context object.');

    window.setDemoType = function(type) {
        const sampleData = {
            Task: {
                id: 2,
                title: 'Review pull requests',
                priority: '5',
                description: 'Go through all open PRs and provide feedback.',
                tags: [{ name: 'review', color: '#fbbf24' }],
                due_date: '2026-08-18T17:00:00',
                start_date: '2026-08-16T09:00:00',
                reminder_enabled: true,
                reminder_type: 'before',
                reminder_date: '2026-08-18T12:00:00',
                finished: false,
                created_at: '2026-08-14T10:00:00',
                updated_at: '2026-08-15T08:30:00',
                completed_at: null,
                estimated_minutes: 60,
                spent_minutes: 20,
                parent_task: null
            },
            Goal: {
                id: 3,
                title: 'Launch Q3 marketing campaign',
                status: 'in_progress',
                priority: '3',
                description: 'Coordinate with design and content teams for the campaign launch.',
                tags: [{ name: 'marketing', color: '#60a5fa' }],
                start_date: '2026-08-01',
                due_date: '2026-09-30',
                progress_percentage: 45,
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
                updated_at: '2026-08-01T08:00:00',
                task: { id: 5, title: 'Monthly report' }
            },
            Tag: {
                id: 6,
                name: 'backend',
                color: '#34d399',
                tasks_count: 12,
                created_at: '2026-08-01T08:00:00',
                updated_at: '2026-08-01T08:00:00'
            }
        };
        // merge with common fields
        const newObj = sampleData[type];
        if (!newObj) return;
        // preserve object_type
        const newContext = {
            object_type: type,
            object: newObj
        };
        // Re-render
        renderDetail(newContext);
        console.log(`✅ Switched to ${type} demo`);
    };

})();
