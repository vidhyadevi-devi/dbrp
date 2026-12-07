
document.addEventListener('DOMContentLoaded', function () {

    try {
        window.DASH = JSON.parse(document.body.dataset.dash || '{}');
    } catch (error) {
        window.DASH = {};
    }

    var D = window.DASH;

    D.labels = Array.isArray(D.labels) ? D.labels : [];
    D.work = Array.isArray(D.work) ? D.work : [];
    D.screen = Array.isArray(D.screen) ? D.screen : [];
    D.sleep = Array.isArray(D.sleep) ? D.sleep : [];
    D.risks = Array.isArray(D.risks) ? D.risks : [];
    D.latestRisk = D.latestRisk || '';

    /* PANEL TITLES */

    var titles = {
        overview: 'Dashboard',
        'view-profile': 'View Profile',
        history: 'History Table',
        mentors: 'Available Mentors',
        'request-session': 'Request Session',
        suggestions: 'Suggestions',
        notifications: 'Notifications',
        'wellness-games': 'Wellness Games',
        'wellness-questionnaire': 'Wellness Questionnaire',
        'wellness-results': 'Wellness Results'
    };

    /* CHECK WHETHER THIS IS THE DASHBOARD PAGE */

    var hasDashboardPanels = document.querySelector('.panel') !== null;

    /* SHOW DASHBOARD PANEL */

    function show(id) {

        if (!id || !titles[id]) {
            id = 'overview';
        }

        var selectedPanel = document.getElementById(id);

        if (!selectedPanel || !selectedPanel.classList.contains('panel')) {
            id = 'overview';
        }

        document.querySelectorAll('.panel').forEach(function (panel) {
            panel.classList.toggle('show', panel.id === id);
        });

        document.querySelectorAll('.menu button[data-panel]').forEach(function (button) {
            button.classList.toggle('active', button.dataset.panel === id);
        });

        var activeButton = document.querySelector(
            '.menu button[data-panel="' + id + '"]'
        );

        document.querySelectorAll('.group').forEach(function (group) {
            group.classList.toggle(
                'open',
                activeButton ? group.contains(activeButton) : false
            );
        });

        var heading = document.getElementById('panel-title');

        if (heading) {
            heading.textContent = titles[id];
        }

        window.scrollTo(0, 0);
    }

    /* SIDEBAR GROUP OPEN AND CLOSE */

    document.querySelectorAll('.group-head').forEach(function (button) {

        button.addEventListener('click', function () {

            var group = button.closest('.group');

            if (!group) {
                return;
            }

            var wasOpen = group.classList.contains('open');

            document.querySelectorAll('.group').forEach(function (item) {
                item.classList.remove('open');
            });

            if (!wasOpen) {
                group.classList.add('open');
                button.setAttribute('aria-expanded', 'true');
            } else {
                button.setAttribute('aria-expanded', 'false');
            }

            document.querySelectorAll('.group-head').forEach(function (otherButton) {
                if (otherButton !== button) {
                    otherButton.setAttribute('aria-expanded', 'false');
                }
            });
        });
    });

    /* SIDEBAR MENU NAVIGATION */

    document.querySelectorAll('.menu button[data-panel]').forEach(function (button) {

        button.addEventListener('click', function () {
            show(button.dataset.panel);
        });
    });

    /* QUICK ACTION NAVIGATION */

    document.querySelectorAll('[data-go]').forEach(function (button) {

        button.addEventListener('click', function () {
            show(button.dataset.go);
        });
    });

    /* DRAW CHARTS */

    function drawCharts() {

        if (typeof Chart === 'undefined') {
            return;
        }

        var lineCanvas = document.getElementById('lineChart');

        if (lineCanvas && !lineCanvas.dataset.chartCreated) {

            new Chart(lineCanvas, {
                type: 'line',
                data: {
                    labels: D.labels,
                    datasets: [
                        {
                            label: 'Work hours',
                            data: D.work,
                            borderColor: '#7c5cbf',
                            backgroundColor: '#7c5cbf22',
                            tension: 0.35,
                            fill: true
                        },
                        {
                            label: 'Screen time',
                            data: D.screen,
                            borderColor: '#4a90d9',
                            tension: 0.35
                        },
                        {
                            label: 'Sleep hours',
                            data: D.sleep,
                            borderColor: '#3dbf9a',
                            tension: 0.35
                        }
                    ]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: true
                }
            });

            lineCanvas.dataset.chartCreated = 'true';
        }

        var riskCanvas = document.getElementById('riskChart');

        if (riskCanvas && !riskCanvas.dataset.chartCreated) {

            var counts = {
                Low: 0,
                Medium: 0,
                High: 0
            };

            D.risks.forEach(function (risk) {
                if (counts[risk] !== undefined) {
                    counts[risk]++;
                }
            });

            new Chart(riskCanvas, {
                type: 'doughnut',
                data: {
                    labels: ['Low', 'Medium', 'High'],
                    datasets: [{
                        data: [
                            counts.Low,
                            counts.Medium,
                            counts.High
                        ],
                        backgroundColor: [
                            '#3dbf9a',
                            '#f2b134',
                            '#e5484d'
                        ]
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: true
                }
            });

            riskCanvas.dataset.chartCreated = 'true';
        }
    }

    /* TIME-BASED GREETING */

    var greeting = document.getElementById('greet');

    if (greeting) {

        var hour = new Date().getHours();

        if (hour < 12) {
            greeting.textContent = '☀️ Good morning';
        } else if (hour < 17) {
            greeting.textContent = '🌤️ Good afternoon';
        } else {
            greeting.textContent = '🌙 Good evening';
        }
    }

    /* OPEN REQUESTED PANEL ONLY ON DASHBOARD */

    var params = new URLSearchParams(window.location.search);
    var requestedPanel = params.get('panel');

    if (hasDashboardPanels) {
        show(requestedPanel || 'overview');
    }

    /* NOTIFICATION POP-UP */

    function showNotificationToast(message) {

        var toast = document.createElement('div');

        toast.className = 'notification-toast';

        var content = document.createElement('div');
        content.className = 'toast-content';

        var icon = document.createElement('span');
        icon.className = 'toast-icon';
        icon.textContent = '🔔';

        var heading = document.createElement('strong');
        heading.textContent = 'New Notification';

        var paragraph = document.createElement('p');
        paragraph.textContent = message;

        var link = document.createElement('a');
        link.href = '/notifications';
        link.textContent = 'View Notifications';

        var close = document.createElement('button');
        close.className = 'toast-close';
        close.setAttribute('aria-label', 'Close');
        close.textContent = '×';

        content.appendChild(heading);
        content.appendChild(paragraph);
        content.appendChild(link);

        toast.appendChild(icon);
        toast.appendChild(content);
        toast.appendChild(close);

        document.body.appendChild(toast);

        close.addEventListener('click', function () {
            toast.remove();
        });

        setTimeout(function () {
            toast.remove();
        }, 5000);
    }

    /* SHOW POP-UP AFTER FORM SUBMISSION */

    if (params.get('notification') === '1') {

        showNotificationToast(
            'Your new wellness notifications are available.'
        );

        params.delete('notification');

        var remainingQuery = params.toString();

        window.history.replaceState(
            {},
            document.title,
            window.location.pathname +
            (remainingQuery ? '?' + remainingQuery : '')
        );
    }

    /* INITIALIZE CHARTS ONLY ON DASHBOARD */

    if (hasDashboardPanels) {
        drawCharts();
    }

});
