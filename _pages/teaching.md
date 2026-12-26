---
layout: lab
permalink: /teaching/
title: teaching
description: Course syllabi and notes
nav: true
nav_order: 6
---
<blockquote class="teaching-quote">
  <p>&ldquo;One of the principal objects of theoretical research in any department of knowledge is to find the point of view from which the subject appears in its greatest simplicity.&rdquo;</p>
  <footer>&mdash; J. Willard Gibbs</footer>
</blockquote>

<blockquote class="teaching-quote">
  <p>&ldquo;Thermodynamics is a funny subject. The first time you go through it, you don&rsquo;t understand it at all. The second time you go through it, you think you understand it, except for one or two points. The third time you go through it, you know you don&rsquo;t understand it, but by that time you are so used to the subject, it doesn&rsquo;t bother you anymore.&rdquo;</p>
  <footer>&mdash; attributed to Arnold Sommerfeld</footer>
</blockquote>

<p>The courses I have taught at Berkeley are listed below. I provide syllabi and course materials for some of them.</p>

<ol class="course-list">
  {% for course in site.data.teaching %}
  <li>{{ course.term }}, {{ course.number }} : {{ course.name }}{% if course.note %} ({{ course.note }}){% endif %}
    {% if course.syllabus or course.materials %}<span class="course-links">{% if course.syllabus %}<a href="{{ '/assets/course_materials/' | append: course.syllabus | relative_url }}" target="_blank" rel="noopener" data-goatcounter-click="download/{{ course.syllabus }}" data-goatcounter-title="{{ course.number }}, {{ course.term }}: Syllabus">Syllabus</a>{% endif %}{% if course.syllabus and course.materials %} &middot; {% endif %}{% if course.materials %}<a href="{{ '/teaching/' | append: course.key | append: '/' | relative_url }}">Course materials</a>{% endif %}</span>{% endif %}
  </li>
  {% endfor %}
</ol>
