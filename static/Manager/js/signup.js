(function () {
    'use strict';

    document.addEventListener('DOMContentLoaded', function () {

        // ——— Elements ———
        const signupForm   = document.getElementById('signupForm');
        const emailInput   = document.querySelector('input[name="email"]');
        const pwd1Input    = document.querySelector('input[name="password1"]');
        const pwd2Input    = document.querySelector('input[name="password2"]');

        const emailErr     = document.getElementById('signupEmailError');
        const pwd1Err      = document.getElementById('signupPassword1Error');
        const pwd2Err      = document.getElementById('signupPassword2Error');

        const strengthBars = document.querySelectorAll('#passwordStrength .bar');
        const strengthText = document.getElementById('strengthText');
        const ruleItems    = document.querySelectorAll('#passwordRequirements li');

        // ——— Password visibility toggles ———
        document.querySelectorAll('.toggle-password').forEach(function (btn) {
            btn.addEventListener('click', function () {
                const input = this.closest('.input-wrap').querySelector('input');
                const icon  = this.querySelector('i');
                if (!input) return;
                if (input.type === 'password') {
                    input.type = 'text';
                    icon.classList.replace('fa-eye', 'fa-eye-slash');
                } else {
                    input.type = 'password';
                    icon.classList.replace('fa-eye-slash', 'fa-eye');
                }
            });
        });

        // ——— Rule engine (mirrors CustomPasswordValidator) ———
        function checkRules(password, email) {
            const emailName = email ? email.split('@')[0].toLowerCase() : '';
            return {
                minLength:       password.length >= 8,
                hasUpper:        /[A-Z]/.test(password),
                hasLower:        /[a-z]/.test(password),
                hasNumber:       /\d/.test(password),
                hasSpecial:      /[!@#$%^&*(),.?":{}|<>]/.test(password),
                noPasswordWord:  password.length > 0 && !password.toLowerCase().includes('password'),
                noEmailUsername: password.length > 0 && (!emailName || !password.toLowerCase().includes(emailName))
            };
        }

        // ——— Update checklist + strength meter ———
        function updateUI() {
            const password = pwd1Input ? pwd1Input.value : '';
            const email    = emailInput ? emailInput.value : '';
            const rules    = checkRules(password, email);

            // ——— Update checklist ———
            ruleItems.forEach(function (li) {
                const ruleKey = li.dataset.rule;
                if (rules[ruleKey]) {
                    li.classList.add('met');
                } else {
                    li.classList.remove('met');
                }
            });

            // ——— Update strength bars ———
            if (!strengthText || strengthBars.length === 0) return;

            strengthBars.forEach(function (bar) {
                bar.classList.remove('active', 'weak', 'medium', 'strong');
            });

            const checks = [
                rules.minLength, rules.hasUpper, rules.hasLower,
                rules.hasNumber, rules.hasSpecial,
                rules.noPasswordWord, rules.noEmailUsername
            ];
            const total  = checks.length;
            const passed = checks.filter(Boolean).length;

            let barsActive = 0, level = '', label = 'Password strength', color = 'var(--text-muted, #6b7aa3)';

            if (password.length === 0) {
                label = 'Password strength';
            } else if (passed <= 2) {
                barsActive = 1; level = 'weak';
                label = 'Weak — ' + passed + '/' + total + ' requirements';
                color = '#f87171';
            } else if (passed <= 4) {
                barsActive = 2; level = 'medium';
                label = 'Fair — ' + passed + '/' + total + ' requirements';
                color = '#fbbf24';
            } else if (passed <= 6) {
                barsActive = 3; level = 'medium';
                label = 'Good — ' + passed + '/' + total + ' requirements';
                color = '#fbbf24';
            } else {
                barsActive = 4; level = 'strong';
                label = 'Strong — all ' + total + ' requirements met ✓';
                color = '#6ee7b7';
            }

            for (let i = 0; i < barsActive && i < strengthBars.length; i++) {
                strengthBars[i].classList.add('active');
            }
            if (barsActive > 0) {
                strengthBars[barsActive - 1].classList.add(level);
            }

            strengthText.textContent = label;
            strengthText.style.color = color;
        }

        // ——— Listeners ———
        if (pwd1Input) pwd1Input.addEventListener('input', updateUI);
        if (emailInput) emailInput.addEventListener('input', updateUI);
        updateUI(); // run once in case of autofill

        // ——— Submit validation ———
        if (signupForm) {
            signupForm.addEventListener('submit', function (e) {
                let valid = true;

                // Email
                if (!emailInput || !emailInput.value.includes('@')) {
                    if (emailErr) emailErr.classList.add('show');
                    valid = false;
                } else if (emailErr) {
                    emailErr.classList.remove('show');
                }

                // Password rules
                const rules  = checkRules(pwd1Input.value, emailInput ? emailInput.value : '');
                const failed = [];
                if (!rules.minLength)       failed.push('at least 8 characters');
                if (!rules.hasUpper)        failed.push('one uppercase letter');
                if (!rules.hasLower)        failed.push('one lowercase letter');
                if (!rules.hasNumber)       failed.push('one number');
                if (!rules.hasSpecial)      failed.push('one special character');
                if (!rules.noPasswordWord)  failed.push("no 'password' word");
                if (!rules.noEmailUsername) failed.push('must not contain your email username');

                if (failed.length > 0) {
                    if (pwd1Err) {
                        pwd1Err.textContent = 'Password must contain: ' + failed.join(', ') + '.';
                        pwd1Err.classList.add('show');
                    }
                    valid = false;
                } else if (pwd1Err) {
                    pwd1Err.classList.remove('show');
                }

                // Confirm password
                if (!pwd2Input || pwd1Input.value !== pwd2Input.value || pwd2Input.value === '') {
                    if (pwd2Err) pwd2Err.classList.add('show');
                    valid = false;
                } else if (pwd2Err) {
                    pwd2Err.classList.remove('show');
                }

                if (!valid) e.preventDefault();
            });
        }

        console.log('✨ TaskMaster Signup loaded — requirements + strength meter active.');
    });
})();