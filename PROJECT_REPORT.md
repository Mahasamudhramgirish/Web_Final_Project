# Campus Lost and Found Portal

> Replace this outline with the prescribed Sai University report format, cover page, declaration, and institutional details.

## 1. Introduction

## 2. Problem Statement

## 3. Objectives

## 4. Scope

## 5. Requirements Analysis

### Functional Requirements

- Users can report lost or found items.
- Users can search and filter items.
- Users can view item information and submit claims.
- Staff can update or resolve item reports.

### Non-Functional Requirements

- The application should be responsive.
- Data should remain available through persistent storage.
- API responses should use standard HTTP status codes.

## 6. System Architecture

The browser communicates with a Python HTTP server through REST-style JSON endpoints. SQLite stores item and claim records.

## 7. Technology Stack

- Frontend: HTML, CSS, JavaScript
- Backend: Python
- Database: SQLite
- API testing: Postman

## 8. Database Design

### Items Table

Stores title, description, category, location, status, date, reporter details, image URL, and timestamps.

### Claims Table

Stores the item reference, claimant details, proof description, status, and timestamp.

## 9. Implementation

Describe the source modules, API routes, UI pages, validation, and database operations.

## 10. Testing

Include screenshots of successful Postman requests and application views. Attach the API collection export.

## 11. Results

Add screenshots and a description of the implemented workflows.

## 12. Limitations

- No account authentication is implemented.
- Claim approval is not restricted by a staff role.
- Image URLs are stored instead of uploaded image files.

## 13. Future Enhancements

- Campus authentication
- Email notifications
- Image uploads
- Claim moderation dashboard
- Geolocation

## 14. Conclusion

## 15. References

## 16. Appendix

Include source code structure, Postman evidence, database schema, and deployment steps.
