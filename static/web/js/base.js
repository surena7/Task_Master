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

        // ——— The example task list in the hero: tick tasks on and off ———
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