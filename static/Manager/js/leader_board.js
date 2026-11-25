(function() {
    'use strict';

    // ——— Mock Data (simulates Django ORM query) ———
    // In a real Django view, you'd do:
    // from django.db.models import Count
    // leaderboard = CustomUser.objects.annotate(
    //     completed_tasks=Count('task', filter=Q(task__finished=True))
    // ).order_by('-completed_tasks')[:10]
    
    // const users = [
    //     { id: 1, username: 'sarah_chen', email: 'sarah@taskmaster.io', completed_tasks: 124 },
    //     { id: 2, username: 'alex_rivera', email: 'alex@taskmaster.io', completed_tasks: 98 },
    //     { id: 3, username: 'jamie_kim', email: 'jamie@taskmaster.io', completed_tasks: 87 },
    //     { id: 4, username: 'jordan_lee', email: 'jordan@taskmaster.io', completed_tasks: 65 },
    //     { id: 5, username: 'taylor_smith', email: 'taylor@taskmaster.io', completed_tasks: 54 },
    //     { id: 6, username: 'morgan_wu', email: 'morgan@taskmaster.io', completed_tasks: 48 },
    //     { id: 7, username: 'riley_johnson', email: 'riley@taskmaster.io', completed_tasks: 41 },
    //     { id: 8, username: 'avery_davis', email: 'avery@taskmaster.io', completed_tasks: 35 },
    //     { id: 9, username: 'cameron_brown', email: 'cameron@taskmaster.io', completed_tasks: 29 },
    //     { id: 10, username: 'quinn_wilson', email: 'quinn@taskmaster.io', completed_tasks: 22 },
    // ];

    // ——— Populate Table ———
    const tbody = document.getElementById('tableBody');
    users.forEach((user, index) => {
        const rank = index + 1;
        let rankClass = '';
        if (rank === 1) rankClass = 'gold';
        else if (rank === 2) rankClass = 'silver';
        else if (rank === 3) rankClass = 'bronze';

        const initials = user.username.split('_').map(w => w[0]).join('').toUpperCase();

        const tr = document.createElement('tr');
        tr.innerHTML = `
            <td class="rank-col ${rankClass}">#${rank}</td>
            <td>
                <div class="user-col">
                    <div class="mini-avatar">${initials}</div>
                    <div class="user-info">
                        <div class="name">${user.username.replace('_', ' ').replace(/\b\w/g, l => l.toUpperCase())}</div>
                        <div class="email">${user.email}</div>
                    </div>
                </div>
            </td>
            <td class="tasks-col">${user.completed_tasks}</td>
        `;
        tbody.appendChild(tr);
    });

    // ——— Animated Stats Counter ———
    const statNumbers = document.querySelectorAll('.stat-number[data-target]');

    if ('IntersectionObserver' in window) {
        const observer = new IntersectionObserver((entries) => {
            entries.forEach(entry => {
                if (entry.isIntersecting) {
                    const el = entry.target;
                    const target = parseFloat(el.getAttribute('data-target'));
                    const isFloat = target % 1 !== 0;
                    const duration = 1800;
                    const startTime = performance.now();

                    function updateCounter(currentTime) {
                        const elapsed = currentTime - startTime;
                        const progress = Math.min(elapsed / duration, 1);
                        const eased = 1 - Math.pow(1 - progress, 4);
                        const current = eased * target;

                        if (isFloat) {
                            el.textContent = current.toFixed(1);
                        } else {
                            el.textContent = Math.floor(current).toLocaleString();
                        }

                        if (progress < 1) {
                            requestAnimationFrame(updateCounter);
                        } else {
                            if (isFloat) {
                                el.textContent = target.toFixed(1);
                            } else {
                                el.textContent = target.toLocaleString();
                            }
                        }
                    }
                    requestAnimationFrame(updateCounter);
                    observer.unobserve(el);
                }
            });
        }, { threshold: 0.25 });

        statNumbers.forEach(el => observer.observe(el));
    } else {
        // Fallback
        statNumbers.forEach(el => {
            const target = parseFloat(el.getAttribute('data-target'));
            el.textContent = target;
        });
    }

    // ——— Console hint ———
    console.log('🏆 TaskMaster Leaderboard loaded successfully!');
    console.log('📊 Displaying top 10 users by completed tasks.');

})();