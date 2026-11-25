(function() {
    'use strict';

    // ——— Simulate Django context ———
    // In a real template, you'd have:
    // const deleteContext = {
    //     object_type: '{{ object_type }}',
    //     object: {{ object|json_script:"object-data" }},
    //     delete_url: '{% url "Manager:task_delete" object.pk %}'
    // };
    // For demo, we use sample data. Change this to test different types.

    const deleteContext = {
        object_type: 'Task', // 'Task', 'Goal', 'RecurringTask', 'Tag'
        object: {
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
        },
        // delete_url: '/task/1/delete/'  // would be Django URL
    };

    // ——— Render function ———
    function renderDelete(context) {
        const type = context.object_type;
        const obj = context.object;

        // Set type badge
        document.getElementById('deleteTypeBadge').innerHTML =
            `<i class="fas fa-trash-alt"></i> Delete ${type}`;

        // Set title
        let name = obj.title || obj.name || 'Untitled';
        document.getElementById('deleteTitle').textContent = `Delete "${name}"?`;

        // Build details
        const detailsContainer = document.getElementById('itemDetails');
        detailsContainer.innerHTML = '';

        // Helper: format date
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

        function formatDateShort(dateStr) {
            if (!dateStr) return '—';
            const date = new Date(dateStr);
            if (isNaN(date.getTime())) return dateStr;
            return date.toLocaleDateString('en-US', {
                year: 'numeric',
                month: 'short',
                day: 'numeric'
            });
        }

        function addRow(label, value) {
            if (value === null || value === undefined || value === '') value = '—';
            const row = document.createElement('div');
            row.className = 'detail-row';
            const labelEl = document.createElement('span');
            labelEl.className = 'detail-label';
            labelEl.textContent = label;
            const valueEl = document.createElement('span');
            valueEl.className = 'detail-value';
            if (typeof value === 'string' && value.includes('<')) {
                valueEl.innerHTML = value;
            } else {
                valueEl.textContent = value;
            }
            row.appendChild(labelEl);
            row.appendChild(valueEl);
            detailsContainer.appendChild(row);
        }

        // ——— Render based on type ———
        if (type === 'Task') {
            // Title highlight
            const titleRow = document.createElement('div');
            titleRow.className = 'item-title-highlight';
            titleRow.innerHTML = `<i class="fas fa-list-check"></i> ${obj.title || 'Untitled'}`;
            detailsContainer.appendChild(titleRow);

            const priorityMap = {
                '1': '📋 Neither',
                '2': '⏰ Urgent, not important',
                '3': '🗂️ Neither urgent nor important',
                '4': '📌 Important, not urgent',
                '5': '⚡ Urgent & Important'
            };
            addRow('Priority', priorityMap[obj.priority] || obj.priority || '—');
            addRow('Due Date', formatDate(obj.due_date));
            addRow('Start Date', formatDate(obj.start_date));

            // Tags
            let tagsHtml = '—';
            if (obj.tags && obj.tags.length) {
                tagsHtml = obj.tags.map(t =>
                    `<span class="tag-chip"><span class="color-dot" style="background:${t.color || '#7c6df0'};"></span>${t.name}</span>`
                ).join(' ');
            }
            addRow('Tags', tagsHtml);

            // Reminder
            let reminderHtml = obj.reminder_enabled ?
                `<span style="color:var(--accent-3);">✅ Enabled</span> (${obj.reminder_type})` :
                `<span style="color:var(--text-muted);">❌ Disabled</span>`;
            addRow('Reminder', reminderHtml);

            addRow('Status', obj.finished ?
                '<span class="status-badge done">✅ Completed</span>' :
                '<span class="status-badge">⏳ Pending</span>');

            addRow('Created', formatDate(obj.created_at));
            addRow('Updated', formatDate(obj.updated_at));

            if (obj.estimated_minutes) {
                addRow('Estimated', obj.estimated_minutes + ' min');
            }
            if (obj.spent_minutes) {
                addRow('Spent', obj.spent_minutes + ' min');
            }

        } else if (type === 'Goal') {
            const titleRow = document.createElement('div');
            titleRow.className = 'item-title-highlight';
            titleRow.innerHTML = `<i class="fas fa-bullseye"></i> ${obj.title || 'Untitled'}`;
            detailsContainer.appendChild(titleRow);

            const statusMap = {
                'pending': 'Pending',
                'in_progress': 'In Progress',
                'completed': 'Completed',
                'canceled': 'Canceled',
                'postponed': 'Postponed'
            };
            const statusClass = obj.status === 'completed' ? 'done' : '';
            addRow('Status', `<span class="status-badge ${statusClass}">${statusMap[obj.status] || obj.status || '—'}</span>`);

            const priorityMap = { '1': 'Low', '2': 'Medium', '3': 'High', '4': 'Urgent' };
            addRow('Priority', priorityMap[obj.priority] || obj.priority || '—');

            // Progress
            if (obj.progress_percentage !== undefined && obj.progress_percentage !== null) {
                addRow('Progress', obj.progress_percentage + '%');
            }

            addRow('Start Date', formatDateShort(obj.start_date));
            addRow('Due Date', formatDateShort(obj.due_date));

            // Tags
            let tagsHtml = '—';
            if (obj.tags && obj.tags.length) {
                tagsHtml = obj.tags.map(t =>
                    `<span class="tag-chip"><span class="color-dot" style="background:${t.color || '#7c6df0'};"></span>${t.name}</span>`
                ).join(' ');
            }
            addRow('Tags', tagsHtml);

            addRow('Created', formatDate(obj.created_at));
            addRow('Updated', formatDate(obj.updated_at));

            if (obj.description) {
                addRow('Description', obj.description.length > 60 ? obj.description.substring(0, 60) + '…' : obj
                    .description);
            }

        } else if (type === 'RecurringTask') {
            const titleRow = document.createElement('div');
            titleRow.className = 'item-title-highlight';
            const taskName = obj.task ? obj.task.title : (obj.title || 'Recurring Task');
            titleRow.innerHTML = `<i class="fas fa-rotate"></i> ${taskName}`;
            detailsContainer.appendChild(titleRow);

            const cycleMap = {
                'daily': 'Daily',
                'weekly': 'Weekly',
                'monthly': 'Monthly',
                'annually': 'Annually'
            };
            addRow('Repeat Cycle', cycleMap[obj.repeat_cycle] || obj.repeat_cycle || '—');
            addRow('Custom Interval', obj.custom_repeat_cycle ? obj.custom_repeat_cycle + ' days' : '—');

            if (obj.week_days) {
                const dayMap = {
                    '1': 'Monday',
                    '2': 'Tuesday',
                    '3': 'Wednesday',
                    '4': 'Thursday',
                    '5': 'Friday',
                    '6': 'Saturday',
                    '7': 'Sunday'
                };
                addRow('Week Day', dayMap[obj.week_days] || obj.week_days);
            }
            if (obj.month_days) {
                addRow('Month Day', obj.month_days);
            }

            addRow('End of Cycle', formatDateShort(obj.end_of_the_cycle) || 'Never');
            addRow('Active', obj.is_active ?
                '<span style="color:var(--accent-3);">✅ Yes</span>' :
                '<span style="color:var(--text-muted);">❌ No</span>');

            addRow('Created', formatDate(obj.created_at));
            addRow('Updated', formatDate(obj.updated_at));

        } else if (type === 'Tag') {
            const titleRow = document.createElement('div');
            titleRow.className = 'item-title-highlight';
            const color = obj.color || '#7c6df0';
            titleRow.innerHTML =
                `<i class="fas fa-tag" style="color:${color};"></i> ${obj.name || 'Untitled'}`;
            detailsContainer.appendChild(titleRow);

            // Color swatch
            addRow('Color',
                `<span style="display:inline-block;width:24px;height:24px;border-radius:50%;background:${color};border:1px solid rgba(255,255,255,0.1);vertical-align:middle;"></span> ${color}`
                );

            // Count of tasks using this tag (if available)
            if (obj.tasks_count !== undefined) {
                addRow('Tasks Using', obj.tasks_count);
            }

            addRow('Created', formatDate(obj.created_at));
            addRow('Updated', formatDate(obj.updated_at));
        }

        // If no details were added (fallback), show a basic row
        if (detailsContainer.children.length === 0) {
            addRow('ID', obj.id || '—');
            addRow('Name', obj.title || obj.name || 'Untitled');
            addRow('Created', formatDate(obj.created_at));
        }
    }

    // ——— Confirm delete handler ———
    document.getElementById('confirmDeleteBtn').addEventListener('click', function() {
        const type = deleteContext.object_type;
        const name = deleteContext.object.title || deleteContext.object.name || 'this item';
        // Show a final confirmation before "deleting"
        if (confirm(`Are you absolutely sure you want to delete "${name}"?\nThis action cannot be undone.`)) {
            alert(`🗑️ ${type} "${name}" has been deleted successfully! (demo)`);
            // In a real Django app, you'd redirect to the delete URL:
            // window.location.href = deleteContext.delete_url;
            // Or use a form POST.
        }
    });

    // ——— Initialize with sample data ———
    renderDelete(deleteContext);

    // ——— Allow switching demo types via console ———
    console.log('💡 To test other types, run:');
    console.log('  window.setDeleteType("Goal")');
    console.log('  window.setDeleteType("RecurringTask")');
    console.log('  window.setDeleteType("Tag")');
    console.log('Sample data is in deleteContext.object.');

    window.setDeleteType = function(type) {
        const sampleData = {
            Task: {
                id: 2,
                title: 'Review pull requests',
                priority: '5',
                description: 'Go through all open PRs and provide feedback.',
                tags: [{ name: 'review', color: '#fbbf24' }, { name: 'urgent', color: '#f87171' }],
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
                tags: [{ name: 'marketing', color: '#60a5fa' }, { name: 'high', color: '#f87171' }],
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
        const newObj = sampleData[type];
        if (!newObj) return;
        const newContext = {
            object_type: type,
            object: newObj
        };
        // Copy over any extra fields
        deleteContext.object_type = type;
        deleteContext.object = newObj;
        renderDelete(newContext);
        console.log(`✅ Switched to ${type} delete preview`);
    };

    // ——— Keyboard shortcut: Escape to go back ———
    document.addEventListener('keydown', function(e) {
        if (e.key === 'Escape') {
            history.back();
        }
    });

})();
