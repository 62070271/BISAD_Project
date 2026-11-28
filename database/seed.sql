-- ============================================================================
-- BISAD zoo ticketing - demo data (fictional, safe to publish)
--
-- Run after database/schema.sql. Safe to run more than once.
-- Demo logins (email / password):
--   customer@example.com   / demo1234   (Customer: buys tickets)
--   financial@example.com  / demo1234   (Financial: approves payment slips)
--   reception@example.com  / demo1234   (Reception: scans QR codes)
-- The user_password values below are bcrypt hashes of "demo1234", in the
-- format PHP's password_hash() produces. Each account has its own random
-- salt, which is why the three hashes differ.
-- ============================================================================

SET NAMES utf8mb4;
USE `bisad_zoo`;

-- Ticket ids 1, 2, 5 and 6 are hardcoded in src/index.php and src/function.php.
INSERT INTO `TICKET` (`ticket_id`, `type`, `price`, `description`) VALUES
(1, 'Thai_kid', 30, 'สำหรับเด็กที่มีความสูงไม่เกิน 135 cm.'),
(2, 'Thai_adult', 150, 'สำหรับผู้ใหญ่ที่มีอายุ ยี่สิบปี บริบูรณ์ หรือความสูงเกิน 135 cm'),
(5, 'Foreigner_kid', 150, 'สำหรับเด็กต่างชาติ ที่มีความสูงไม่เกิน 135 cm.'),
(6, 'Foreigner_Adult', 250, 'สำหรับผู้ใหญ่ต่างชาติ ที่มีอายุ ยี่สิบปี บริบูรณ์ หรือความสูงเกิน 135 cm')
ON DUPLICATE KEY UPDATE
  `type` = VALUES(`type`),
  `price` = VALUES(`price`),
  `description` = VALUES(`description`);

INSERT INTO `USER` (`user_id`, `first_name`, `last_name`, `Tel`, `email`, `user_password`, `gender`, `year_of_birth`, `user_type`, `user_image`) VALUES
(1, 'Demo', 'Customer',  '0800000001', 'customer@example.com',  '$2y$10$gzppvOXs7Oalf2cQBxHMw.ySuPV/Md1yO/F3IHm4e4hyPDQ7ezBSq', 'Male', '2000', 'Customer',  'user_default.png'),
(2, 'Demo', 'Financial', '0800000002', 'financial@example.com', '$2y$10$KpV79OwFltN85fpHRVUxKOzrt2oGvsd8UzCrsXmRKYb4CgNVIJXYS', 'Male', '2000', 'Financial', 'user_default.png'),
(3, 'Demo', 'Reception', '0800000003', 'reception@example.com', '$2y$10$NitnOjkSR/WJFp02T/WidODpLrYypIDzeki.JKkUzyT0SLZ5O7qrS', 'Male', '2000', 'Reception', 'user_default.png')
ON DUPLICATE KEY UPDATE
  `first_name` = VALUES(`first_name`),
  `last_name` = VALUES(`last_name`),
  `Tel` = VALUES(`Tel`),
  `email` = VALUES(`email`),
  `user_password` = VALUES(`user_password`),
  `gender` = VALUES(`gender`),
  `year_of_birth` = VALUES(`year_of_birth`),
  `user_type` = VALUES(`user_type`),
  `user_image` = VALUES(`user_image`);
