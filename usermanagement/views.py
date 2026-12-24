from django.shortcuts import render
from .models import ClientProjectSession, UserActivity, WorkflowFeedback , ClientMaster
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView
from .permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework.pagination import PageNumberPagination
from django.db.models import Q
from django.db.models.functions import (
    TruncDay,
    TruncWeek,
    TruncMonth,
)
from django.utils.dateparse import parse_date
from django.db.models import Count, Avg
from .serializers import ClientMasterSerializer
from django.utils import timezone
from datetime import timedelta

class AdminTrackingPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100
    
# User tracking Client, Project and feedback rating
class AdminPanelView(APIView):

    pagination_class = AdminTrackingPagination

    def get_permissions(self):

        if self.request.method == 'GET':
            return [IsAuthenticated(), IsAdminUser()]

        return [IsAuthenticated()]

    # ============================================================
    # ADMIN TRACKING API
    # ============================================================
    def get(self, request):

        queryset = (
            UserActivity.objects
            .select_related('user')
            .order_by('-created_at')
        )

        search = (request.GET.get('search') or '').strip()

        if search:
            for term in search.split():
                queryset = queryset.filter(
                    Q(user__username__icontains=term) |
                    Q(user__first_name__icontains=term) |
                    Q(user__last_name__icontains=term) |
                    Q(user__email__icontains=term) |
                    Q(user__role__icontains=term) |
                    Q(workflow__icontains=term) |
                    Q(client_name__icontains=term) |
                    Q(project_name__icontains=term)
                )
            queryset = queryset.distinct()

        workflow = request.GET.get('workflow')
        role = request.GET.get('role')
        client_name = request.GET.get('client_name')

        if workflow:
            queryset = queryset.filter(workflow=workflow)

        if role:
            queryset = queryset.filter(user__role=role)

        if client_name:
            queryset = queryset.filter(
                client_name__icontains=client_name
            )

        paginator = self.pagination_class()

        page = paginator.paginate_queryset(
            queryset,
            request
        )

        result = []

        for activity in page:

            result.append({
                'activity_id': activity.id,

                'username': activity.user.username,
                'first_name': activity.user.first_name,
                'last_name': activity.user.last_name,
                'email': activity.user.email,
                'role': activity.user.role,

                'workflow': activity.get_workflow_display(),
                'workflow_key': activity.workflow,

                'client_name': activity.client_name,
                'project_name': activity.project_name,

                'created_at': activity.created_at,
                'last_login_date': activity.created_at.strftime('%d/%m/%Y'),
            })

        return paginator.get_paginated_response({
            'tracking': result
        })

    # ============================================================
    # CREATE ACTIVITY
    # ============================================================
    def post(self, request):
 
        user = request.user
        workflow = request.data.get('workflow', '').strip()
        session_id = request.data.get('session_id')
        client_name = request.data.get('client_name', '').strip()
        project_name = request.data.get('project_name', '').strip()
 
        # Check if session_id is provided, map it to client and project
        if session_id:
            try:
                session = ClientProjectSession.objects.filter(
                    id=session_id,
                    user=user,
                    is_active=True,
                    expires_at__gt=timezone.now()
                ).first()
                if not session:
                    return Response(
                        {
                            "error": "PROJECT_SESSION_EXPIRED"
                        },
                        status=403
                    )
                client_name = session.client_name
                project_name = session.project_name
            except ClientProjectSession.DoesNotExist:
                return Response({'error': 'Invalid session_id'}, status=400)
 
        if workflow:
            valid = [c[0] for c in UserActivity.WORKFLOW_CHOICES]
            if workflow not in valid:
                return Response(
                    {'error': f'workflow must be one of: {valid}'},
                    status=400,
                )
 
        activity, created = UserActivity.objects.get_or_create(
            user=user,
            workflow=workflow,
            project_session=session,
            defaults={
                "client_name": session.client_name,
                "project_name": session.project_name,
            }
        )
 
        return Response({
            'status': 'success',
            'message': 'Activity created successfully',
            'session_id': session_id,
            'client_name': client_name,
            'project_name': project_name,
        })
  
class WorkflowFeedbackView(APIView):

    permission_classes = [IsAuthenticated]

    # ============================================================
    # ADMIN FEEDBACK VIEW
    # ============================================================
    def get(self, request):

        rows = (
            WorkflowFeedback.objects
            .select_related('user')
            .order_by('-created_at')
        )

        result = []

        for row in rows:

            result.append({
                'id': row.id,

                # User Information
                'username': row.user.username,
                'first_name': row.user.first_name,
                'last_name': row.user.last_name,
                'email': row.user.email,
                'role': row.user.role,

                # Feedback Information
                'workflow': row.get_workflow_display(),
                'workflow_key': row.workflow,

                'rating': row.rating,
                'feedback': row.feedback,

                'created_at': row.created_at,
            })

        return Response({'feedbacks': result})

    # ============================================================
    # SUBMIT / UPDATE FEEDBACK
    # ============================================================
    def post(self, request):

        user = request.user

        workflow = request.data.get('workflow', '').strip()

        valid_workflows = [
            c[0] for c in WorkflowFeedback.WORKFLOW_CHOICES
        ]

        if workflow not in valid_workflows:
            return Response(
                {
                    'error': (
                        f'workflow must be one of: '
                        f'{valid_workflows}'
                    )
                },
                status=400,
            )

        # Validate rating
        try:
            rating = float(request.data.get('rating', 0))
        except (TypeError, ValueError):
            rating = 0

        valid_ratings = (
            0.5,
            1.0,
            1.5,
            2.0,
            2.5,
            3.0,
            3.5,
            4.0,
            4.5,
            5.0,
        )

        if rating not in valid_ratings:
            return Response(
                {
                    'error': (
                        f'rating must be one of '
                        f'{valid_ratings}'
                    )
                },
                status=400,
            )

        feedback_text = request.data.get(
            'feedback',
            ''
        ).strip()

        obj, created = WorkflowFeedback.objects.update_or_create(
            user=user,
            workflow=workflow,
            defaults={
                'rating': rating,
                'feedback': feedback_text,
            }
        )

        return Response({
            'status': 'updated' if not created else 'submitted',
            'workflow': workflow,
            'rating': rating,
            'feedback': feedback_text,
        })
        
class ClientProjectSessionView(APIView):
 
    permission_classes = [IsAuthenticated]
 
    def post(self, request):
        client_name = request.data.get('client_name', '').strip()
        project_name = request.data.get('project_name', '').strip()
 
        if not client_name:
            return Response(
                {'error': 'client_name is required'},
                status=400
            )
 
        ClientProjectSession.objects.filter(
            user=request.user,
            is_active=True
        ).update(is_active=False)

        session = ClientProjectSession.objects.create(
            user=request.user,
            client_name=client_name,
            project_name=project_name,
            expires_at=timezone.now() + timedelta(hours=1),
            is_active=True
        )
 
        return Response({
            'status': 'session_created',
            'session_id': session.id,
            'client_name': session.client_name,
            'project_name': session.project_name,
        })
    def get(self, request):

        session = ClientProjectSession.objects.filter(
            user=request.user,
            is_active=True
        ).order_by("-created_at").first()

        if not session:
            return Response({
                "expired": True
            })

        if session.expires_at <= timezone.now():

            session.is_active = False
            session.save()

            return Response({
                "expired": True
            })

        return Response({
            "expired": False,
            "session_id": session.id,
            "client_name": session.client_name,
            "project_name": session.project_name
        })
        
class AdminAnalyticsView(APIView):

    permission_classes = [
        IsAuthenticated,
        IsAdminUser,
    ]

    def get(self, request):

        # =====================================================
        # QUERY PARAMS
        # =====================================================

        period = request.GET.get('period', 'day')

        start_date = request.GET.get('start_date')
        end_date = request.GET.get('end_date')

        workflow = request.GET.get('workflow')
        client_name = request.GET.get('client_name')
        project_name = request.GET.get('project_name')
        username = request.GET.get('username')

        # =====================================================
        # ACTIVITY QUERYSET
        # =====================================================

        queryset = (
            UserActivity.objects
            .select_related('user')
        )

        # =====================================================
        # FEEDBACK QUERYSET
        # =====================================================

        feedback_queryset = (
            WorkflowFeedback.objects
            .select_related('user')
        )

        # =====================================================
        # DATE FILTER
        # =====================================================

        if start_date and end_date:

            queryset = queryset.filter(
                created_at__date__range=[
                    parse_date(start_date),
                    parse_date(end_date),
                ]
            )

            feedback_queryset = feedback_queryset.filter(
                created_at__date__range=[
                    parse_date(start_date),
                    parse_date(end_date),
                ]
            )

        # =====================================================
        # OPTIONAL FILTERS
        # =====================================================

        if workflow:

            queryset = queryset.filter(
                workflow=workflow
            )

            feedback_queryset = feedback_queryset.filter(
                workflow=workflow
            )

        if client_name:

            queryset = queryset.filter(
                client_name__icontains=client_name
            )

        if project_name:

            queryset = queryset.filter(
                project_name__icontains=project_name
            )

        if username:

            queryset = queryset.filter(
                user__username__icontains=username
            )

            feedback_queryset = feedback_queryset.filter(
                user__username__icontains=username
            )

        # =====================================================
        # TIME GROUPING
        # =====================================================

        if period == 'day':
            trunc = TruncDay('created_at')

        elif period == 'week':
            trunc = TruncWeek('created_at')

        elif period == 'month':
            trunc = TruncMonth('created_at')

        else:
            return Response(
                {'error': 'Invalid period'},
                status=400
            )

        # =====================================================
        # SUMMARY
        # =====================================================

        summary = {

            'total_runs': queryset.count(),

            'total_users': (
                queryset
                .values('user')
                .distinct()
                .count()
            ),

            'total_clients': (
                queryset
                .exclude(client_name='')
                .values('client_name')
                .distinct()
                .count()
            ),

            'total_projects': (
                queryset
                .exclude(project_name='')
                .values('project_name')
                .distinct()
                .count()
            ),
        }

        # =====================================================
        # WORKFLOW COUNTS
        # =====================================================

        workflow_counts = (
            queryset
            .values('workflow')
            .annotate(
                count=Count('id')
            )
            .order_by('-count')
        )

        # =====================================================
        # CLIENT COUNTS
        # =====================================================

        client_counts = (
            queryset
            .exclude(client_name='')
            .values('client_name')
            .annotate(
                count=Count('id')
            )
            .order_by('-count')
        )

        # =====================================================
        # PROJECT COUNTS
        # =====================================================

        project_counts = (
            queryset
            .exclude(project_name='')
            .values('project_name')
            .annotate(
                count=Count('id')
            )
            .order_by('-count')
        )

        # =====================================================
        # USER COUNTS
        # =====================================================

        user_counts = (
            queryset
            .values(
                'user__username',
                'user__email',
                'user__role'
            )
            .annotate(
                count=Count('id')
            )
            .order_by('-count')
        )

        # =====================================================
        # CLIENT ANALYTICS
        # =====================================================

        clients = (
            queryset
            .exclude(client_name='')
            .values('client_name')
            .annotate(
                total_runs=Count('id'),
                unique_projects=Count(
                    'project_name',
                    distinct=True
                ),
                unique_users=Count(
                    'user',
                    distinct=True
                )
            )
            .order_by('-total_runs')
        )

        # =====================================================
        # FEEDBACK SUMMARY
        # =====================================================

        feedback_summary = {

            'total_feedbacks': (
                feedback_queryset.count()
            ),

            'average_rating': (
                feedback_queryset.aggregate(
                    avg=Avg('rating')
                )['avg'] or 0
            )
        }

        # =====================================================
        # RATING DISTRIBUTION
        # =====================================================

        rating_distribution = (
            feedback_queryset
            .values('rating')
            .annotate(
                count=Count('id')
            )
            .order_by('rating')
        )

        # =====================================================
        # WORKFLOW FEEDBACK ANALYTICS
        # =====================================================

        workflow_feedbacks = (
            feedback_queryset
            .values('workflow')
            .annotate(
                total_feedbacks=Count('id'),
                average_rating=Avg('rating')
            )
            .order_by('-average_rating')
        )

        # =====================================================
        # USER FEEDBACK ANALYTICS
        # =====================================================

        user_feedbacks = (
            feedback_queryset
            .values(
                'user__username',
                'user__email',
                'user__role'
            )
            .annotate(
                total_feedbacks=Count('id'),
                average_rating=Avg('rating')
            )
            .order_by('-average_rating')
        )

        # =====================================================
        # OVERALL TIMELINE
        # =====================================================

        timeline = (
            queryset
            .annotate(date=trunc)
            .values('date')
            .annotate(
                total_runs=Count('id')
            )
            .order_by('date')
        )

        # =====================================================
        # WORKFLOW TIMELINE
        # =====================================================

        workflow_timeline = (
            queryset
            .annotate(date=trunc)
            .values(
                'date',
                'workflow'
            )
            .annotate(
                total_runs=Count('id')
            )
            .order_by('date')
        )

        # =====================================================
        # CLIENT TIMELINE
        # =====================================================

        client_timeline = (
            queryset
            .exclude(client_name='')
            .annotate(date=trunc)
            .values(
                'date',
                'client_name'
            )
            .annotate(
                total_runs=Count('id')
            )
            .order_by('date')
        )

        # =====================================================
        # PROJECT TIMELINE
        # =====================================================

        project_timeline = (
            queryset
            .exclude(project_name='')
            .annotate(date=trunc)
            .values(
                'date',
                'project_name'
            )
            .annotate(
                total_runs=Count('id')
            )
            .order_by('date')
        )

        # =====================================================
        # RESPONSE
        # =====================================================

        return Response({

            # Activity Summary
            'summary': summary,

            # Activity Analytics
            'workflow_counts': workflow_counts,
            'client_counts': client_counts,
            'project_counts': project_counts,
            'user_counts': user_counts,

            # Client Analytics
            'clients': clients,

            # Feedback Analytics
            'feedback_summary': feedback_summary,
            'rating_distribution': rating_distribution,
            'workflow_feedbacks': workflow_feedbacks,
            'user_feedbacks': user_feedbacks,

            # Timelines
            'timeline': timeline,
            'workflow_timeline': workflow_timeline,
            'client_timeline': client_timeline,
            'project_timeline': project_timeline,
        })
        
# Client name Add API

class ClientMasterView(APIView):

    def get_permissions(self):

        # everyone can fetch dropdown
        if self.request.method == "GET":
            return [IsAuthenticated()]

        # CRUD only admin
        return [IsAuthenticated(), IsAdminUser()]

    # =========================================
    # GET ALL CLIENTS
    # =========================================

    def get(self, request):

        clients = ClientMaster.objects.filter(
            is_active=True
        )

        serializer = ClientMasterSerializer(
            clients,
            many=True
        )

        return Response({
            "clients": serializer.data
        })


    # =========================================
    # CREATE CLIENT
    # =========================================

    def post(self, request):

        serializer = ClientMasterSerializer(
            data=request.data
        )

        if serializer.is_valid():

            serializer.save()

            return Response({
                "message":"Client created",
                "data":serializer.data
            })

        return Response(
            serializer.errors,
            status=400
        )


    # =========================================
    # UPDATE CLIENT
    # =========================================

    def put(self, request):

        client_id = request.data.get("id")

        client = ClientMaster.objects.filter(
            id=client_id
        ).first()

        if not client:
            return Response(
                {"error":"Client not found"},
                status=404
            )

        serializer = ClientMasterSerializer(
            client,
            data=request.data,
            partial=True
        )

        if serializer.is_valid():

            serializer.save()

            return Response({
                "message":"Updated",
                "data":serializer.data
            })

        return Response(
            serializer.errors,
            status=400
        )


    # =========================================
    # DELETE CLIENT
    # =========================================

    def delete(self, request):

        client_id = request.GET.get("id")

        client = ClientMaster.objects.filter(
            id=client_id
        ).first()

        if not client:
            return Response(
                {"error":"Client not found"},
                status=404
            )

        client.delete()

        return Response({
            "message":"Deleted successfully"
        })


class UserUploadPermissionView(APIView):
    """Admin API to list users and manage document upload permissions for CRM Chat and Article Interpretation AI."""

    permission_classes = [IsAuthenticated, IsAdminUser]

    def get(self, request):
        from django.contrib.auth import get_user_model
        User = get_user_model()

        queryset = User.objects.all().order_by('id')
        search = (request.GET.get('search') or '').strip()
        if search:
            for term in search.split():
                queryset = queryset.filter(
                    Q(username__icontains=term) |
                    Q(first_name__icontains=term) |
                    Q(last_name__icontains=term) |
                    Q(email__icontains=term) |
                    Q(role__icontains=term)
                )
            queryset = queryset.distinct()

        users = [
            {
                'id': u.id,
                'username': u.username,
                'first_name': u.first_name,
                'last_name': u.last_name,
                'email': u.email,
                'role': u.role,
                'can_upload_crm_chat': u.can_upload_crm_chat,
                'can_upload_article_interpretation': u.can_upload_article_interpretation,
            }
            for u in queryset
        ]
        return Response({'users': users})

    def _update_user_permissions(self, User, item):
        user_id = item.get('user_id')
        if not user_id:
            return None, 'user_id is required'
        user = User.objects.filter(id=user_id).first()
        if not user:
            return None, f'User {user_id} not found'

        update_fields = []
        if 'can_upload_crm_chat' in item:
            user.can_upload_crm_chat = bool(item['can_upload_crm_chat'])
            update_fields.append('can_upload_crm_chat')
        if 'can_upload_article_interpretation' in item:
            user.can_upload_article_interpretation = bool(item['can_upload_article_interpretation'])
            update_fields.append('can_upload_article_interpretation')

        if update_fields:
            user.save(update_fields=update_fields)

        return {
            'id': user.id,
            'username': user.username,
            'email': user.email,
            'can_upload_crm_chat': user.can_upload_crm_chat,
            'can_upload_article_interpretation': user.can_upload_article_interpretation,
        }, None

    def patch(self, request):
        from django.contrib.auth import get_user_model
        User = get_user_model()

        if 'users' in request.data and isinstance(request.data['users'], list):
            updated = []
            for item in request.data['users']:
                res, err = self._update_user_permissions(User, item)
                if err:
                    return Response({'error': err}, status=400 if 'required' in err else 404)
                updated.append(res)
            return Response({'status': 'success', 'updated_users': updated})

        res, err = self._update_user_permissions(User, request.data)
        if err:
            return Response({'error': err}, status=400 if 'required' in err else 404)
        return Response({'status': 'success', 'user': res})

    def post(self, request):
        return self.patch(request)


class UserDocumentAuditLogView(APIView):
    """Admin API to view and filter user document upload/download audit logs."""

    permission_classes = [IsAuthenticated, IsAdminUser]

    def get(self, request):
        from .models import UserDocumentAuditLog

        queryset = UserDocumentAuditLog.objects.select_related('user').order_by('-created_at')

        user_id = request.GET.get('user_id')
        action = request.GET.get('action')
        module = request.GET.get('module')
        search = (request.GET.get('search') or '').strip()

        if user_id:
            queryset = queryset.filter(user_id=user_id)
        if action in ('upload', 'download'):
            queryset = queryset.filter(action=action)
        if module:
            queryset = queryset.filter(module=module)
        if search:
            for term in search.split():
                queryset = queryset.filter(
                    Q(user__username__icontains=term) |
                    Q(user__first_name__icontains=term) |
                    Q(user__last_name__icontains=term) |
                    Q(user__email__icontains=term) |
                    Q(file_name__icontains=term)
                )
            queryset = queryset.distinct()

        try:
            page = max(int(request.GET.get('page', 1)), 1)
            page_size = min(max(int(request.GET.get('page_size', 50)), 1), 200)
        except (TypeError, ValueError):
            page, page_size = 1, 50

        total = queryset.count()
        start = (page - 1) * page_size
        rows = queryset[start:start + page_size]

        logs = []
        for row in rows:
            if row.file_size is None:
                formatted_size = None
            elif row.file_size >= 1024 * 1024:
                formatted_size = f"{round(row.file_size / (1024 * 1024), 2)} MB"
            else:
                formatted_size = f"{round(row.file_size / 1024, 2)} KB"

            logs.append({
                'id': row.id,
                'user_id': row.user_id,
                'username': row.user.username,
                'first_name': row.user.first_name,
                'last_name': row.user.last_name,
                'email': row.user.email,
                'action': row.action,
                'module': row.get_module_display(),
                'file_name': row.file_name,
                'file_size': formatted_size,
                'file_url': row.file_url.split('?', 1)[0] if row.file_url else None,
                'ip_address': row.ip_address,
                'created_at': row.created_at.date().isoformat(),
            })

        return Response({
            'total': total,
            'page': page,
            'page_size': page_size,
            'logs': logs,
        })