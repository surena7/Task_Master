(function() {
        'use strict';

        // ——— Filter buttons ———
        const filterBtns = document.querySelectorAll('.filter-group button');
        filterBtns.forEach(btn => {
            btn.addEventListener('click', function() {
                filterBtns.forEach(b => b.classList.remove('active'));
                this.classList.add('active');
                const filter = this.dataset.filter;
                // demo: just show alert
                alert(`📅 Filtering tasks: ${filter}`);
                // In real Django, you'd update the task list via HTMX or fetch
            });
        });

        // ——— Task check toggle (interactive demo) ———
        document.querySelectorAll('.task-check').forEach(check => {
            check.addEventListener('click', function(e) {
                e.stopPropagation();
                const parent = this.closest('.task-item');
                const title = parent.querySelector('.task-info .title');
                const tag = parent.querySelector('.meta .tag.done-tag, .meta .tag.urgent');
                this.classList.toggle('done');
                title.classList.toggle('done');
                if (this.classList.contains('done')) {
                    this.innerHTML = '<i class="fas fa-check"></i>';
                    if (tag) {
                        tag.textContent = 'Done';
                        tag.className = 'tag done-tag';
                    }
                    // update count
                    updateTaskCounts();
                } else {
                    this.innerHTML = '<i class="fas fa-check"></i>';
                    if (tag) {
                        tag.textContent = 'Pending';
                        tag.className = 'tag';
                    }
                    updateTaskCounts();
                }
            });
        });

        // ——— Update task counts (demo) ———
        function updateTaskCounts() {
            const total = document.querySelectorAll('.task-item').length;
            const done = document.querySelectorAll('.task-check.done').length;
            const pending = total - done;
            const countEl = document.querySelector('.task-section .section-header .count');
            if (countEl) {
                countEl.textContent = `${total} tasks (${done} done)`;
            }
            // update stats
            const statNumbers = document.querySelectorAll('.stat-item .stat-number');
            if (statNumbers.length >= 4) {
                // just update total tasks stat
                const totalStat = statNumbers[0];
                if (totalStat) {
                    // keep it simple: just show total
                }
            }
        }

        // ——— Quick action buttons (already have inline onclick) ———
        // Additional: sidebar nav buttons (already have inline onclick)

        // ——— Leaderboard link ———
        document.querySelector('.leaderboard-link').addEventListener('click', function(e) {
            e.preventDefault();
            alert('🏆 Leaderboard page (demo)');
        });

        // ——— Logout button ———
        document.querySelectorAll('[onclick*="Logging out"]').forEach(el => {
            // already handled by inline onclick
        });

        // ——— Add Task button (within task section) ———
        document.querySelector('.task-section .section-header + div + div')?.addEventListener('click', function(e) {
            if (e.target.closest('button')) {
                // already has inline onclick
            }
        });

        console.log('✨ TaskMaster Dashboard loaded!');
    })();
