---
layout: lab
permalink: /teaching/
title: teaching
description: Course syllabi and notes
nav: true
nav_order: 6
---
<ol class="course-list">
  {% for course in site.data.teaching %}
  <li>{{ course.term }}, {{ course.number }} : {{ course.name }}{% if course.note %} ({{ course.note }}){% endif %}
    {% if course.syllabus or course.materials %}<span class="course-links">{% if course.syllabus %}<a href="{{ '/assets/course_materials/' | append: course.syllabus | relative_url }}" target="_blank" rel="noopener">Syllabus</a>{% endif %}{% if course.syllabus and course.materials %} &middot; {% endif %}{% if course.materials %}<a href="{{ '/teaching/' | append: course.key | append: '/' | relative_url }}">Course materials</a>{% endif %}</span>{% endif %}
  </li>
  {% endfor %}
</ol>
