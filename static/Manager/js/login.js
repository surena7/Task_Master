// login.js
(function() {
    'use strict';

    const loginForm = document.getElementById('loginForm');

    // ——— Password visibility toggle ———
    document.querySelectorAll('.toggle-password').forEach(btn => {
        btn.addEventListener('click', function() {
            const input = this.closest('.input-wrap').querySelector('input');
            const icon = this.querySelector('i');
            if (input.type === 'password') {
                input.type = 'text';
                icon.classList.remove('fa-eye');
                icon.classList.add('fa-eye-slash');
            } else {
                input.type = 'password';
                icon.classList.remove('fa-eye-slash');
                icon.classList.add('fa-eye');
            }
        });
    });

    // ——— Client-side validation (username + password) ———
    function validateLogin(e) {
        e.preventDefault();

        // Django renders {{ form.username }} with id="id_username"
        // and {{ form.password }} with id="id_password"
        const usernameInput = document.getElementById('id_username');
        const passwordInput = document.getElementById('id_password');

        const usernameErr = document.getElementById('loginUsernameError');
        const passwordErr = document.getElementById('loginPasswordError');

        let valid = true;

        // Username check
        if (!usernameInput || !usernameInput.value || usernameInput.value.trim().length < 3) {
            if (usernameErr) usernameErr.classList.add('show');
            valid = false;
        } else {
            if (usernameErr) usernameErr.classList.remove('show');
        }

        // Password check
        if (!passwordInput || !passwordInput.value || passwordInput.value.length < 4) {
            if (passwordErr) {
                passwordErr.textContent = 'Password must be at least 4 characters.';
                passwordErr.classList.add('show');
            }
            valid = false;
        } else {
            if (passwordErr) passwordErr.classList.remove('show');
        }

        if (valid) {
            // Let Django handle the actual submission
            loginForm.submit();
        }
    }

    if (loginForm) {
        loginForm.addEventListener('submit', validateLogin);
    }

    // ——— Clear error message on focus ———
    document.querySelectorAll('.input-wrap input').forEach(input => {
        input.addEventListener('focus', function() {
            const group = this.closest('.form-group');
            if (group) {
                const err = group.querySelector('.error-message');
                if (err) err.classList.remove('show');
            }
        });
    });

    // ——— Show error on blur for empty required fields ———
    document.querySelectorAll('.input-wrap input[required]').forEach(input => {
        input.addEventListener('blur', function() {
            if (!this.value) {
                const group = this.closest('.form-group');
                if (group) {
                    const err = group.querySelector('.error-message');
                    if (err) err.classList.add('show');
                }
            }
        });
    });

    console.log('✨ TaskMaster Login template loaded successfully!');
})();