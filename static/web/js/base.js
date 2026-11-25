(function() {
        'use strict';

        // ——— Navbar scroll effect ———
        const navbar = document.getElementById('navbar');
        let lastScroll = 0;

        window.addEventListener('scroll', function() {
            const currentScroll = window.pageYOffset || document.documentElement.scrollTop;
            if (currentScroll > 40) {
                navbar.classList.add('scrolled');
            } else {
                navbar.classList.remove('scrolled');
            }
            lastScroll = currentScroll;
        });

        // ——— Animated counters (Intersection Observer) ———
        const statNumbers = document.querySelectorAll('.stat-number');

        if ('IntersectionObserver' in window) {
            const observer = new IntersectionObserver((entries) => {
                entries.forEach(entry => {
                    if (entry.isIntersecting) {
                        const el = entry.target;
                        const target = parseFloat(el.getAttribute('data-target'));
                        const isFloat = target % 1 !== 0;
                        const duration = 2000; // ms
                        const startTime = performance.now();

                        function updateCounter(currentTime) {
                            const elapsed = currentTime - startTime;
                            const progress = Math.min(elapsed / duration, 1);
                            // easeOutQuart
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
            }, { threshold: 0.25, rootMargin: '0px 0px -40px 0px' });

            statNumbers.forEach(el => observer.observe(el));
        } else {
            // fallback: show targets directly
            statNumbers.forEach(el => {
                const target = parseFloat(el.getAttribute('data-target'));
                if (target % 1 !== 0) {
                    el.textContent = target.toFixed(1);
                } else {
                    el.textContent = target.toLocaleString();
                }
            });
        }

        // ——— Small interactive: hover effect on task items (demo) ———
        document.querySelectorAll('.task-item .check').forEach(check => {
            check.addEventListener('click', function(e) {
                e.stopPropagation();
                const parent = this.closest('.task-item');
                const text = parent.querySelector('.task-text');
                const tag = parent.querySelector('.task-tag');
                this.classList.toggle('done');
                text.classList.toggle('done');
                if (this.classList.contains('done')) {
                    this.innerHTML = '<i class="fas fa-check"></i>';
                    if (tag) {
                        tag.textContent = 'Done';
                        tag.className = 'task-tag done-tag';
                    }
                } else {
                    this.innerHTML = '<i class="fas fa-check"></i>';
                    if (tag) {
                        tag.textContent = 'Pending';
                        tag.className = 'task-tag';
                    }
                }
            });
        });

        // ——— Smooth anchor (for demo buttons) ———
        document.querySelectorAll('a[href^="#"]').forEach(anchor => {
            anchor.addEventListener('click', function(e) {
                const href = this.getAttribute('href');
                if (href === '#') return;
                e.preventDefault();
                const target = document.querySelector(href);
                if (target) {
                    target.scrollIntoView({ behavior: 'smooth', block: 'start' });
                }
            });
        });

        console.log('✨ Task Master template loaded successfully!');
    })();