(function() {
    'use strict';

    // ——— Modal controls ———
    window.openModal = function(id) {
        const overlay = document.getElementById(id);
        if (overlay) {
            overlay.classList.add('active');
            document.body.style.overflow = 'hidden';
        }
    };

    window.closeModal = function(id) {
        const overlay = document.getElementById(id);
        if (overlay) {
            overlay.classList.remove('active');
            document.body.style.overflow = '';
        }
    };

    // Close modal on backdrop click
    document.querySelectorAll('.modal-overlay').forEach(overlay => {
        overlay.addEventListener('click', function(e) {
            if (e.target === this) {
                this.classList.remove('active');
                document.body.style.overflow = '';
            }
        });
    });

    // Close modal on Escape key
    document.addEventListener('keydown', function(e) {
        if (e.key === 'Escape') {
            document.querySelectorAll('.modal-overlay.active').forEach(overlay => {
                overlay.classList.remove('active');
                document.body.style.overflow = '';
            });
        }
    });

    // ——— Form submit handler (demo) ———
    window.handleSubmit = function(e, modalId) {
        e.preventDefault();
        const form = e.target;
        const formData = new FormData(form);
        const data = {};

        // gather data for display
        for (let [key, value] of formData.entries()) {
            if (key === 'csrfmiddlewaretoken') continue;
            if (key === 'tags' || key === 'tag') {
                if (!data[key]) data[key] = [];
                data[key].push(value);
            } else {
                data[key] = value;
            }
        }

        // show a nice success message
        const formName = modalId.replace('Modal', '');
        alert(`✅ ${formName} submitted successfully!\n\n` +
            JSON.stringify(data, null, 2)
            .replace(/{/g, '')
            .replace(/}/g, '')
            .replace(/"/g, '')
            .replace(/,/g, '\n')
        );

        // optionally close the modal
        closeModal(modalId);

        // reset form (optional)
        form.reset();
    };

    // ——— Reminder fields toggle ———
    const reminderCheck = document.getElementById('reminderEnabled');
    const reminderFields = document.getElementById('reminderFields');

    if (reminderCheck && reminderFields) {
        function toggleReminderFields() {
            reminderFields.style.opacity = reminderCheck.checked ? '1' : '0.4';
            reminderFields.querySelectorAll('select, input').forEach(el => {
                el.disabled = !reminderCheck.checked;
            });
        }
        reminderCheck.addEventListener('change', toggleReminderFields);
        toggleReminderFields(); // initial state
    }

    // ——— Recurring cycle field hints ———
    const cycleSelect = document.getElementById('repeatCycle');
    const weekGroup = document.getElementById('weekDaysGroup');
    const monthGroup = document.getElementById('monthDaysGroup');

    if (cycleSelect && weekGroup && monthGroup) {
        function updateRecurringHints() {
            const val = cycleSelect.value;
            // show/hide relevant fields
            weekGroup.style.display = val === 'weekly' ? 'block' : 'block';
            monthGroup.style.display = val === 'monthly' ? 'block' : 'block';

            // add subtle visual cue
            const weekInput = weekGroup.querySelector('input');
            const monthInput = monthGroup.querySelector('input');
            if (weekInput) {
                weekInput.placeholder = val === 'weekly' ? 'e.g. 1=Mon (required)' : 'e.g. 1=Mon';
                weekInput.required = val === 'weekly';
            }
            if (monthInput) {
                monthInput.placeholder = val === 'monthly' ? 'e.g. 15 (required)' : 'e.g. 15';
                monthInput.required = val === 'monthly';
            }
        }
        cycleSelect.addEventListener('change', updateRecurringHints);
        updateRecurringHints();
    }

    // ——— Demo: set default date/time values for task ———
    const taskDueDate = document.querySelector('input[name="due_date"]');
    if (taskDueDate) {
        const now = new Date();
        const local = new Date(now.getTime() - now.getTimezoneOffset() * 60000);
        taskDueDate.value = local.toISOString().slice(0, 16);
    }

    const taskStartDate = document.querySelector('input[name="start_date"]');
    if (taskStartDate) {
        const now = new Date();
        const local = new Date(now.getTime() - now.getTimezoneOffset() * 60000);
        taskStartDate.value = local.toISOString().slice(0, 16);
    }

    const reminderDate = document.querySelector('input[name="reminder_date"]');
    if (reminderDate) {
        const future = new Date(Date.now() + 86400000 * 2);
        const local = new Date(future.getTime() - future.getTimezoneOffset() * 60000);
        reminderDate.value = local.toISOString().slice(0, 16);
    }

    // ——— Set default date for goal ———
    const goalStart = document.querySelector('#goalForm input[name="start_date"]');
    if (goalStart) {
        const now = new Date();
        const local = new Date(now.getTime() - now.getTimezoneOffset() * 60000);
        goalStart.value = local.toISOString().slice(0, 10);
    }
    const goalDue = document.querySelector('#goalForm input[name="due_date"]');
    if (goalDue) {
        const future = new Date(Date.now() + 86400000 * 14);
        const local = new Date(future.getTime() - future.getTimezoneOffset() * 60000);
        goalDue.value = local.toISOString().slice(0, 10);
    }

    // ——— Set default recurring end date ———
    const recurringEnd = document.querySelector('input[name="end_of_the_cycle"]');
    if (recurringEnd) {
        const future = new Date(Date.now() + 86400000 * 90);
        const local = new Date(future.getTime() - future.getTimezoneOffset() * 60000);
        recurringEnd.value = local.toISOString().slice(0, 10);
    }

    // ——— Console log ———
    console.log('✨ TaskMaster · Add Forms loaded successfully!');
    console.log('📋 Forms available: Task, Goal, RecurringTask, Tag');
    console.log('💡 Click any card or button to open a modal.');

})();
