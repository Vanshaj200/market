resource "aws_ecr_repository" "app" {
  #checkov:skip=CKV_AWS_136:AWS-managed encryption is used; a customer-managed key adds cost

  name                 = var.name
  image_tag_mutability = "IMMUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_cloudwatch_log_group" "app" {
  #checkov:skip=CKV_AWS_158:AWS-managed encryption is used; a customer-managed key adds cost

  name              = "/ecs/${var.name}"
  retention_in_days = 365
}

# Least privilege: pull this one image, write this one log group, read this one secret.
resource "aws_iam_role" "execution" {
  name = "${var.name}-execution"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ecs-tasks.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "execution" {
  name = "start-tasks"
  role = aws_iam_role.execution.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        # This action does not support a narrower resource.
        Effect   = "Allow"
        Action   = "ecr:GetAuthorizationToken"
        Resource = "*"
      },
      {
        Effect   = "Allow"
        Action   = ["ecr:BatchCheckLayerAvailability", "ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer"]
        Resource = aws_ecr_repository.app.arn
      },
      {
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.app.arn}:*"
      },
      {
        Effect   = "Allow"
        Action   = "secretsmanager:GetSecretValue"
        Resource = aws_db_instance.mysql.master_user_secret[0].secret_arn
      },
    ]
  })
}

resource "aws_ecs_cluster" "main" {
  name = var.name

  setting {
    name  = "containerInsights"
    value = "enabled"
  }
}

locals {
  image     = "${aws_ecr_repository.app.repository_url}:${var.image_tag}"
  db_secret = aws_db_instance.mysql.master_user_secret[0].secret_arn

  db_environment = [
    { name = "MYSQL_HOST", value = aws_db_instance.mysql.address },
    { name = "MYSQL_PORT", value = "3306" },
    { name = "MYSQL_DB", value = aws_db_instance.mysql.db_name },
    { name = "MYSQL_SSL_CA", value = "/etc/ssl/certs/rds-global-bundle.pem" },
  ]

  db_secrets = [
    { name = "MYSQL_USER", valueFrom = "${local.db_secret}:username::" },
    { name = "MYSQL_PASSWORD", valueFrom = "${local.db_secret}:password::" },
  ]

  logging = {
    logDriver = "awslogs"
    options = {
      "awslogs-group"         = aws_cloudwatch_log_group.app.name
      "awslogs-region"        = var.region
      "awslogs-stream-prefix" = "app"
    }
  }
}

# API and dashboard share one task, so the API listens on localhost only.
resource "aws_ecs_task_definition" "web" {
  family                   = "${var.name}-web"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 512
  memory                   = 1024
  execution_role_arn       = aws_iam_role.execution.arn

  container_definitions = jsonencode([
    {
      name             = "api"
      image            = local.image
      essential        = true
      command          = ["uvicorn", "api.main:app", "--host", "127.0.0.1", "--port", "8000"]
      environment      = local.db_environment
      secrets          = local.db_secrets
      logConfiguration = local.logging
    },
    {
      name             = "dashboard"
      image            = local.image
      essential        = true
      command          = ["gunicorn", "dashboard.app:server", "--bind", "0.0.0.0:8050", "--workers", "2", "--timeout", "120"]
      environment      = [{ name = "API_BASE_URL", value = "http://127.0.0.1:8000" }]
      portMappings     = [{ containerPort = 8050, protocol = "tcp" }]
      dependsOn        = [{ containerName = "api", condition = "START" }]
      logConfiguration = local.logging
    },
  ])
}

# One-off task: creates the tables, loads the dataset and runs the clustering.
resource "aws_ecs_task_definition" "seed" {
  #checkov:skip=CKV_AWS_336:the seeder writes the dataset and model files

  family                   = "${var.name}-seed"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 1024
  memory                   = 4096
  execution_role_arn       = aws_iam_role.execution.arn

  container_definitions = jsonencode([
    {
      name             = "seed"
      image            = local.image
      essential        = true
      command          = ["python", "seed.py"]
      environment      = local.db_environment
      secrets          = local.db_secrets
      logConfiguration = local.logging
    },
  ])
}

resource "aws_lb" "main" {
  #checkov:skip=CKV_AWS_91:access logs need an extra S3 bucket; not added for this demo
  #checkov:skip=CKV2_AWS_20:HTTPS needs a domain and certificate; access is limited to allowed_cidr
  #checkov:skip=CKV2_AWS_28:WAF adds monthly cost; access is limited to allowed_cidr

  name                       = var.name
  load_balancer_type         = "application"
  security_groups            = [aws_security_group.alb.id]
  subnets                    = aws_subnet.public[*].id
  drop_invalid_header_fields = true
  enable_deletion_protection = var.deletion_protection
}

resource "aws_lb_target_group" "dashboard" {
  #checkov:skip=CKV_AWS_378:HTTPS needs a domain and certificate; access is limited to allowed_cidr

  name        = var.name
  port        = 8050
  protocol    = "HTTP"
  target_type = "ip"
  vpc_id      = aws_vpc.main.id

  health_check {
    path = "/"
  }
}

# HTTP only: HTTPS needs a domain name and certificate. Access is limited to allowed_cidr.
resource "aws_lb_listener" "http" {
  #checkov:skip=CKV_AWS_2:HTTPS needs a domain and certificate; access is limited to allowed_cidr
  #checkov:skip=CKV_AWS_103:HTTPS needs a domain and certificate; access is limited to allowed_cidr

  load_balancer_arn = aws_lb.main.arn
  port              = 80
  protocol          = "HTTP"

  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.dashboard.arn
  }
}

resource "aws_ecs_service" "web" {
  #checkov:skip=CKV_AWS_333:public IP avoids NAT gateway cost; inbound is limited to the load balancer

  name            = "web"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.web.arn
  desired_count   = var.desired_count
  launch_type     = "FARGATE"

  # A public IP gives outbound access without paying for a NAT gateway.
  # Inbound traffic is still limited to the load balancer by the security group.
  network_configuration {
    subnets          = aws_subnet.public[*].id
    security_groups  = [aws_security_group.app.id]
    assign_public_ip = true
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.dashboard.arn
    container_name   = "dashboard"
    container_port   = 8050
  }

  depends_on = [aws_lb_listener.http, aws_iam_role_policy.execution]
}
