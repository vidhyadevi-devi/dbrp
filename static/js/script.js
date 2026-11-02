document.addEventListener('DOMContentLoaded', function () {

  /* =========================================
     HEADER SCROLL EFFECT
  ========================================= */

  const header = document.getElementById('site-header');

  if (header) {
      function updateHeader() {
          header.classList.toggle('scrolled', window.scrollY > 10);
      }

      updateHeader();
      window.addEventListener('scroll', updateHeader);
  }


  /* =========================================
     COUNT-UP ANIMATION
  ========================================= */

  function countUp(element) {
      if (element.dataset.counted === 'true') {
          return;
      }

      element.dataset.counted = 'true';

      const target = parseInt(element.dataset.count, 10) || 0;
      const suffix = element.dataset.suffix || '';
      const steps = 40;
      let currentStep = 0;

      const timer = setInterval(function () {
          currentStep++;

          const value = Math.round(
              (target * currentStep) / steps
          );

          element.textContent = value + suffix;

          if (currentStep >= steps) {
              clearInterval(timer);
          }
      }, 30);
  }


  /* =========================================
     REVEAL ANIMATION
  ========================================= */

  const items = document.querySelectorAll('.reveal');

  if ('IntersectionObserver' in window) {

      const observer = new IntersectionObserver(function (entries) {

          entries.forEach(function (entry) {

              if (!entry.isIntersecting) {
                  return;
              }

              const element = entry.target;

              element.classList.add('visible');

              element.querySelectorAll('[data-count]').forEach(countUp);

              if (element.dataset.count !== undefined) {
                  countUp(element);
              }

              observer.unobserve(element);
          });

      }, {
          threshold: 0.15
      });

      items.forEach(function (element) {
          observer.observe(element);
      });

  } else {

      items.forEach(function (element) {

          element.classList.add('visible');

          element.querySelectorAll('[data-count]').forEach(countUp);

          if (element.dataset.count !== undefined) {
              countUp(element);
          }

      });
  }


  /* =========================================
     DASHBOARD PANEL NAVIGATION
  ========================================= */

  const panels = document.querySelectorAll('.panel');
  const menuButtons = document.querySelectorAll('.menu button[data-panel]');
  const groups = document.querySelectorAll('.menu .group');
  const sidebar = document.getElementById('sidebar');
  const panelTitle = document.getElementById('panel-title');

  const titles = {
      'overview': 'Dashboard',
      'view-profile': 'View Profile',
      'history': 'Prediction History',
      'mentors': 'Available Mentors',
      'request-session': 'Request Session',
      'suggestions': 'Suggestions',
      'notifications': 'Notifications'
  };

  function showPanel(id) {

      const selectedPanel = document.getElementById(id);

      if (!selectedPanel || !selectedPanel.classList.contains('panel')) {
          return;
      }

      panels.forEach(function (panel) {
          panel.classList.remove('show');
      });

      selectedPanel.classList.add('show');

      menuButtons.forEach(function (button) {
          button.classList.toggle(
              'active',
              button.dataset.panel === id
          );
      });

      groups.forEach(function (group) {
          group.classList.remove('open');
      });

      const activeButton = document.querySelector(
          '.menu button[data-panel="' + id + '"]'
      );

      if (activeButton) {
          const parentGroup = activeButton.closest('.group');

          if (parentGroup) {
              parentGroup.classList.add('open');
          }
      }

      if (panelTitle) {
          panelTitle.textContent = titles[id] || 'Dashboard';
      }

      if (sidebar) {
          sidebar.classList.remove('open');
      }

      window.scrollTo({
          top: 0,
          behavior: 'smooth'
      });
  }


  /* =========================================
     DEFAULT DASHBOARD HOME
  ========================================= */

  const urlParams = new URLSearchParams(window.location.search);
  const requestedPanel = urlParams.get('panel');

  if (requestedPanel && document.getElementById(requestedPanel)) {
      showPanel(requestedPanel);
  } else {
      showPanel('overview');
  }


  /* =========================================
     MENU BUTTON CLICK
  ========================================= */

  menuButtons.forEach(function (button) {

      button.addEventListener('click', function () {
          showPanel(button.dataset.panel);
      });

  });


  /* =========================================
     SIDEBAR GROUP EXPANSION
  ========================================= */

  const groupHeaders = document.querySelectorAll('.group-head');

  groupHeaders.forEach(function (button) {

      button.addEventListener('click', function () {

          const currentGroup = button.closest('.group');

          if (!currentGroup) {
              return;
          }

          const wasOpen = currentGroup.classList.contains('open');

          groups.forEach(function (group) {
              group.classList.remove('open');
          });

          if (!wasOpen) {
              currentGroup.classList.add('open');
          }

      });

  });


  /* =========================================
     QUICK ACTION BUTTONS
  ========================================= */

  const quickButtons = document.querySelectorAll('[data-go]');

  quickButtons.forEach(function (button) {

      button.addEventListener('click', function () {
          showPanel(button.dataset.go);
      });

  });


  /* =========================================
     GREETING BASED ON TIME
  ========================================= */

  const greet = document.getElementById('greet');

  if (greet) {

      const hour = new Date().getHours();

      if (hour < 12) {
          greet.textContent = 'Good Morning';
      } else if (hour < 17) {
          greet.textContent = 'Good Afternoon';
      } else {
          greet.textContent = 'Good Evening';
      }

  }

});