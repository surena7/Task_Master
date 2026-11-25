(function() {
    'use strict';

    // ——— Score bars ———
    // The rows are rendered by Django; fill each bar relative to the highest score shown.
    const fills = document.querySelectorAll('.score-bar-fill[data-score]');
    const maxScore = Math.max(0, ...[...fills].map(f => parseFloat(f.dataset.score) || 0));
    setTimeout(() => {  // small delay so the CSS width transition animates
        fills.forEach(fill => {
            const score = parseFloat(fill.dataset.score) || 0;
            fill.textContent = '';
            fill.style.width = maxScore > 0 ? (score / maxScore * 100) + '%' : '0%';
        });
    }, 60);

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

})();