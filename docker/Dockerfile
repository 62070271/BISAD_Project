# Web server for the app: Apache with PHP 8.2 and the two PHP extensions the
# app needs. mysqli talks to the database; gd draws the QR code images.
FROM php:8.2-apache

RUN apt-get update \
 && apt-get install -y --no-install-recommends libpng-dev \
 && docker-php-ext-install mysqli gd \
 && rm -rf /var/lib/apt/lists/*

COPY php.ini /usr/local/etc/php/conf.d/app.ini
